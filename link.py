"""与「麦生活」（mai-life）插件的联动客户端。

设计原则：
1. 只用麦生活的公开 API（@API public=True）与宿主钩子，不 import 它的模块、
   不读它的数据库 —— 它的内部结构随时会变。
2. 所有调用都可能失败：麦生活不在跑、版本不兼容、超时，都只能降级，
   绝不能把异常抛回身体仿真。总开关关闭时一个调用都不发。
3. 跨进程 RPC 有往返开销，状态拉取用固定间隔缓存，不在每个仿真步里调。
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any

from .body import food

# 麦生活 sleep_phase 的取值到睡眠深度的映射（life/life_state.py 的枚举）
SLEEP_DEPTH = {
    "awake": 0.0,
    "woken": 0.0,
    "falling_asleep": 0.35,
    "light_sleep": 0.65,
    "deep_sleep": 1.0,
}

# 日程 kind 到活动强度的映射。energy_load 是麦生活自己的字段（正=恢复，负=消耗），
# 这里只用 kind 做量级判断，不用 energy_load —— 它的单位随场景重写而变。
ACTIVITY_LEVEL = {
    "sleep": 0.0,
    "nap": 0.0,
    "rest": 0.05,
    "meal": 0.10,
    "leisure": 0.15,
    "study": 0.25,
    "work": 0.35,
    "travel": 0.45,
}

MEAL_KINDS = {"meal": ""}

# ---- 麦织（MaiWeave）适配（2026-11-15）----
# 两个日程插件的公开 API 不同名、字段也不同：
#   麦生活  get_life_state + get_current_scene（sleep_phase / current.kind|summary）
#   麦织    get_life_status 单个只读 API（sleeping|quiet / current.kind|title）
# 这里只做单向读取，不改麦织任何东西；字段映射不全就留中性值，绝不猜。
LIFE_PLUGIN_ID = "maibot-community.mai-life"
WEAVE_PLUGIN_ID = "ilworkcn.maiweave"

# 麦织的 plan kind（core/models.py 的 Kind）到活动强度。麦生活没有
# cook / social / diary 三种，这里补上，其余与 ACTIVITY_LEVEL 同量级。
WEAVE_ACTIVITY = {
    "sleep": 0.0,
    "rest": 0.05,
    "diary": 0.05,
    "meal": 0.10,
    "cook": 0.15,
    "leisure": 0.15,
    "social": 0.20,
    "study": 0.25,
    "work": 0.35,
    "travel": 0.45,
}

# ---- 学生插件（maibot-mai-student）适配（2026-12-12）----
# 第三个「日程来源」，与麦生活/麦织并列。它与另外两个的差别要先说清楚：
#   1. 麦生活有 get_life_state + get_current_scene，麦织只有 get_life_status，
#      学生插件 v0.1.0 **没有对外只读接口**。所以本文件是按下面 _pull_student
#      写定的契约实现的：对方实现 get_life_state 就接得上，没实现时 pull()
#      返回空 —— 与「麦生活不在线」走完全同一条降级路径，绝不会把睡眠/活动
#      突然归零。这是有意为之：宁可显示「没接上」，也不假装接上了。
#   2. 它的时段 kind 是 core/clock.py 的 KIND_*（class/break/meal/rest/study/
#      sleep/free），另有 commute/exercise 这类**来源标签**，会被它自己归并进
#      上面七个 kind，所以这张表只列七个，不列永远命中不到的来源标签。
STUDENT_PLUGIN_ID = "maibot-mai-student"

STUDENT_ACTIVITY = {
    "sleep": 0.0,
    "rest": 0.05,
    "break": 0.08,
    "free": 0.10,
    "meal": 0.10,
    "class": 0.20,
    "study": 0.25,
}

# 运动词 -> 程式（cardio / strength / yoga）。detect_exercise() 回答「跑不跑、
# 跑多猛」，这张表回答「跑的是哪一种」，因为间歇结构与 DOMS 强度都按程式分。
# 顺序有意义：先认力量与瑜伽，剩下的才按有氧算（「拉伸」不该被算成跑步）。
# 室内外的「对方声明」保鲜期（秒）。学生插件按课表知道她是在教室、操场还是宿舍，
# 比我们从地点关键词猜准；但它随时可能掉线，所以声明带保鲜期 ——
# 超过这个时长没有新声明，就当对方没说过，退回关键词猜（而不是永远停在最后一次的值）。
INDOOR_TTL = 1800.0

EXERCISE_STYLE_WORDS = (
    ("strength", ("力量", "练腿", "撸铁", "举铁", "深蹲", "卧推", "俯卧撑", "仰卧起坐",
                  "引体", "硬拉", "器械", "核心训练")),
    ("yoga", ("瑜伽", "拉伸", "普拉提", "冥想", "八段锦", "yoga", "stretch")),
    ("cardio", ("跑步", "慢跑", "晨跑", "夜跑", "长跑", "跳绳", "hiit", "游泳", "骑车",
                "单车", "骑行", "打球", "篮球", "羽毛球", "乒乓", "排球", "足球",
                "网球", "爬山", "徒步", "散步", "快走", "跳操", "有氧", "跑")),
)


def style_for_exercise(text: str) -> str:
    """从运动名/摘要认出程式。返回 cardio / strength / yoga，认不出返回空串。

    给 log_exercise 与日程运动共用：前者是外部直接点名，后者是从摘要里认。
    """

    t = str(text or "").strip().lower()
    if not t:
        return ""
    for style, words in EXERCISE_STYLE_WORDS:
        for w in words:
            if w in t:
                return style
    return ""


# 日程摘要里的餐段关键词。麦生活的 summary 是自由文本（"洗漱并吃早餐"/
# "准备午饭"/"准备晚饭"），必须按关键词认出是哪一顿。
# 旧实现直接用身体钟点反推，结果凌晨 00:06 端出一份午饭套餐。
MEAL_SLOT_KEYWORDS = (
    ("breakfast", ("早餐", "早饭", "早点", "早餐", "breakfast")),
    ("lunch", ("午餐", "午饭", "中饭", "中餐", "lunch")),
    ("dinner", ("晚餐", "晚饭", "晚膳", "夜宵", "dinner", "supper")),
)


class LifeLink:
    """麦生活联动客户端：状态缓存 + 日程同步 + 降级。"""

    def __init__(self, ctx, config) -> None:
        self._ctx = ctx
        self._cfg = config
        self._last_pull = 0.0
        self._last_meal_key = ""
        self._cache: dict[str, Any] = {}
        # provider="auto" 的探测结果（v1.3.2）：命中的引擎与插件 ID 一起缓存，
        # 免得每次拉取都去试一个不存在的插件。
        self._auto_provider = ""
        self._auto_plugin = ""
        self._auto_checked = 0.0
        # 最近一个「应答了但没内容」的候选（诊断用，例如 "life:maibot-community.mai-life"）
        self._hollow = ""
        self._fail_count = 0
        self._last_error = ""
        self._last_ok = 0.0
        # 室外天气（2026-11-14）
        self._weather_cache: dict = {}
        self._last_indoor = True
        self._location_hint = ""
        # 对方（日程插件 / 学生插件）明确声明的室内外：None = 没说过。
        # 与 _last_indoor 分开：那个是"上次猜到的"，这个是"别人告诉我的"。
        self._declared_indoor: bool | None = None
        self._declared_indoor_at = 0.0

    # ------------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return bool(self._cfg.enabled)

    def _provider_mode(self) -> str:
        """配置里写的模式：auto / life / weave / student（v1.5.0 增加 student）。"""

        p = str(getattr(self._cfg, "provider", "auto") or "auto").strip().lower()
        if p in ("auto", "自动", "any", "detect", "自动识别"):
            return "auto"
        if p.startswith("student") or p in ("学生", "mai-student", "maistudent", "麦麦学生",
                                            "maibot-student-life", "student-life", "maibot-mai-student"):
            return "student"
        return "weave" if (p.startswith("weave") or p in ("麦织", "maiweave")) else "life"

    def _provider(self) -> str:
        """实际生效的联动对象：life（麦生活）/ weave（麦织）/ student（学生插件）。

        auto 模式返回探测结果；尚未探测出结果时按麦生活预期，让原有分支照常运行。
        注意这里恒不返回 "auto" —— 调用方都是按 life/weave 分派的。
        """

        mode = self._provider_mode()
        if mode != "auto":
            return mode
        return self._auto_provider or "life"

    # 判定「对方到底有没有内容」的字段。三个日程插件都至少会给其中一项：
    # 睡了没、在干什么、下一步是什么。全空说明对方**装了但生活引擎没开** ——
    # 这种回答只能算「应答了」，不能算「接通了」（2026-12-12 实测踩到：
    # 麦生活应答了但 sleep_phase 为空、current 为空，auto 因此一直「连上」它，
    # 学生插件永远轮不到，作息与三餐全都不动）。
    PROBE_FIELDS = ("sleep_phase", "sleeping", "effective_sleeping", "quiet",
                    "current", "kind", "slot_kind", "next_plan")

    @classmethod
    def _substantive(cls, payload: Any) -> bool:
        """对方这次回答里有没有真内容。空壳返回 False。"""

        if not isinstance(payload, dict) or not payload:
            return False
        for key in cls.PROBE_FIELDS:
            value = payload.get(key)
            if isinstance(value, dict):
                if value:
                    return True
            elif isinstance(value, bool):
                # False 也是有意义的信息（"我没在睡"），不能当成空
                return True
            elif value not in (None, ""):
                return True
        return False

    async def _probe(self, plugin_id: str, api_name: str) -> Any:
        """试调一次并返回原始载荷；调不通返回 None。

        刻意不走 _call：探测失败不该污染失败计数。
        """

        try:
            return await self._ctx.api.call(f"{plugin_id}.{api_name}")
        except Exception:  # noqa: BLE001 - 插件没装就是常态，不是错误
            return None

    async def ensure_provider(self) -> None:
        """auto 模式：探测出到底该找哪个日程插件（结果缓存）。"""

        if self._provider_mode() != "auto" or self._auto_provider:
            return
        now = time.time()
        # 插件可能是晚于本插件加载的，所以探测失败也要隔一阵再试，不能一次定终身。
        if self._auto_checked and (now - self._auto_checked) < 300.0:
            return
        self._auto_checked = now
        # 顺序即优先级：都装了就先麦生活、再麦织、最后学生插件。
        # 学生插件这项现在必然探测失败（它没有公开接口），放这里是为了
        # 「它哪天实现了就自动接上」，而不是留一个要改代码的坑。
        for provider, plugin_id, api_name in (
            ("life", LIFE_PLUGIN_ID, "get_life_state"),
            ("weave", WEAVE_PLUGIN_ID, "get_life_status"),
            ("student", STUDENT_PLUGIN_ID, "get_life_state"),
        ):
            payload = await self._probe(plugin_id, api_name)
            if payload is None:
                continue
            if not self._substantive(payload):
                # 应答了但没内容（对方装了却没开生活引擎）：记下来、继续往下试，
                # 不能因为它「活着」就把它当日程来源。
                self._hollow = f"{provider}:{plugin_id}"
                continue
            self._auto_provider = provider
            self._auto_plugin = plugin_id
            # 注意：_hollow 不清空 —— 它是「曾经被跳过的空壳候选」，
            # 排查时正需要知道「为什么没走麦生活」。连上之后仍然留着更有用。
            return

    def _plugin_id(self) -> str:
        # auto 已探明时优先用手探到的 ID（可能不是默认 ID）
        if self._provider_mode() == "auto" and self._auto_plugin:
            return self._auto_plugin
        if self._provider() == "student":
            # 学生插件的 ID 是固定的，没有「填错就打到别人身上」的问题
            return STUDENT_PLUGIN_ID
        if self._provider() == "weave":
            explicit = str(getattr(self._cfg, "host_plugin_id", "") or "")
            # 填的还是麦生活的默认 ID 就等于没填：切到麦织后不该再往麦生活打。
            if not explicit or explicit == LIFE_PLUGIN_ID:
                return WEAVE_PLUGIN_ID
            return explicit
        return str(getattr(self._cfg, "host_plugin_id", "") or LIFE_PLUGIN_ID)

    async def _call(self, api_name: str, **args: Any) -> Any:
        """调麦生活的公开 API；任何失败都返回 None，不抛。"""

        try:
            result = await self._ctx.api.call(
                f"{self._plugin_id()}.{api_name}", **args
            )
            self._fail_count = 0
            self._last_ok = time.time()
            return result
        except Exception as exc:  # noqa: BLE001 - 联动失败必须降级
            self._fail_count += 1
            self._last_error = f"{type(exc).__name__}: {exc}"[:200]
            return None

    # ------------------------------------------------------------------
    async def pull(self) -> dict[str, Any]:
        """拉一次麦生活状态，带间隔缓存。返回规范化后的字典。"""

        if not self.enabled:
            return {}

        # auto 模式先确认该找哪个插件，后面所有分派都读这个结果
        await self.ensure_provider()

        now = time.time()
        interval = max(10.0, float(getattr(self._cfg, "interval_seconds", 60.0)))
        if self._cache and (now - self._last_pull) < interval:
            return self._cache
        self._last_pull = now

        if self._provider() == "weave":
            return await self._pull_weave(now)
        if self._provider() == "student":
            return await self._pull_student(now)

        state = await self._call("get_life_state")
        if not isinstance(state, dict) or not state:
            # 拿不到就返回空，调用方据此保持上次的注入值不变，
            # 而不是把睡眠/活动突然归零（会让心率在半夜突然跳回白天水平）。
            return {}

        phase = str(state.get("sleep_phase") or "")
        # 拿不到识别不了的阶段就报 -1（"没有信息"），而不是 0（"明确清醒"）。
        # 早前默认 0 会让引擎把"麦生活没表态"当成"她醒着"，半夜直接把人叫醒。
        sleep = SLEEP_DEPTH.get(phase, -1.0)

        scene = await self._call("get_current_scene")
        current = (scene or {}).get("current") or {}
        kind = str(current.get("kind") or "")
        # 拿不到日程时 activity 记 0（静息中性），不要用 0.15 这种"猜"的默认值：
        # 那个值会经交感项每轮给心率加 1.5 下，等于麦生活一掉线身体就开始"微活动"。
        activity = ACTIVITY_LEVEL.get(kind, 0.15) if kind else 0.0

        norm = {
            "sleep": sleep,
            "activity": activity,
            "phase": phase,
            "kind": kind,
            "summary": str(current.get("summary") or ""),
            "location": str(current.get("location") or ""),
            "energy": float(state.get("energy") or 0.0),
            "hunger": float(state.get("hunger") or 0.0),
            "mood": float(state.get("mood_valence") or 0.0),
            "activity_text": str(state.get("current_activity") or ""),
            # 形状统一：麦生活没有这几项，显式给 None，插件侧不必按 provider 分支
            "next_plan": None,
            "sleep_until": "",
            "mood_ref": float(state.get("mood_valence") or 0.0),
            "energy_ref": float(state.get("energy") or 0.0),
            "behavior": None,
            "ts": now,
        }
        self._cache = norm
        return norm

    # ------------------------------------------------------------------
    async def _pull_weave(self, now: float) -> dict[str, Any]:
        """拉一次麦织状态，规范化成与麦生活同一套字段。

        映射原则：拿得到就映射，拿不到就留中性（0 / 空串），
        绝不替麦织宣布"她醒着"或"她在活动"——那会让身体偏离事实。
        """

        status = await self._call("get_life_status")
        if not isinstance(status, dict) or not status:
            return {}
        if not status.get("ready") or not status.get("enabled"):
            # 麦织没就绪或生活引擎关闭：返回空，调用方保持上次注入值。
            return {}

        current = status.get("current") or {}
        kind = str(current.get("kind") or "")
        summary = str(current.get("title") or "")

        # 麦织没有 sleep_phase，只有三个布尔/时间字段。
        # quiet（安静睡眠）比 sleeping（睡着）更强：quiet 时按深睡算。
        quiet = status.get("quiet")
        sleeping = status.get("effective_sleeping")
        if sleeping is None:
            sleeping = status.get("sleeping")
        if quiet:
            phase, sleep = "deep_sleep", 1.0
        elif sleeping:
            phase, sleep = "light_sleep", 0.65
        else:
            phase, sleep = "awake", 0.0

        activity = WEAVE_ACTIVITY.get(kind, 0.0) if kind else 0.0

        # ---- 2026-11-22 新增：麦织其实还给了这几样，之前没消费 ----
        # next_plan：未来最近的安排（同结构），用它做"下一顿/下一件事"的预判；
        # sleep_until：当前这觉预计结束时间，用它决定醒来时刻；
        # mood / energy：只作**参考**（见下方注释），不写进身体状态；
        # evaluate_behavior：查询"现在适合不适合普通对话/主动交流"，
        #   能覆盖 current 为空但实际在睡（道晚安、临时唤醒）的时段。
        nxt = status.get("next_plan") or None
        next_plan = None
        if isinstance(nxt, dict):
            next_plan = {k: nxt.get(k) for k in
                         ("id", "title", "kind", "start", "end", "location", "status")}
        behavior = {}
        beh = await self._call("evaluate_behavior", behavior="conversation")
        if isinstance(beh, dict):
            behavior = {"decision": str(beh.get("decision") or ""),
                        "reason": str(beh.get("reason") or ""),
                        "until": str(beh.get("until") or "")}

        norm = {
            "sleep": sleep,
            "activity": activity,
            "phase": phase,
            "kind": kind,
            "summary": summary,
            "location": str(status.get("location") or current.get("location") or ""),
            "next_plan": next_plan,
            "sleep_until": str(status.get("sleep_until") or ""),
            "mood_ref": status.get("mood"),
            "energy_ref": status.get("energy"),
            "behavior": behavior,
            # 麦织的 energy 是 0~100；状态里的 mood 按它的文档标 -100~100
            # （±5 是**单次活动**带来的增量，别把两者搞混 —— 本注释 2026-11-22
            # 按麦织源码 core/models.py 更正，旧注释误写成 "-5~5"）。
            # 即便如此仍不透传：身体精力由 ATP 派生、心境底色有自己的驱动，
            # 直传会让两套心情互相覆盖。
            "energy": 0.0,
            "hunger": 0.0,
            "mood": 0.0,
            "activity_text": summary,
            "ts": now,
            "provider": "weave",
        }
        self._cache = norm
        return norm

    # ------------------------------------------------------------------
    @staticmethod
    def _read_indoor(state: dict, current: dict) -> bool | None:
        """从对方快照里读「室内 / 室外」。读不出来返回 None（＝不知道），绝不猜。

        认这几种写法（都在顶层，除最后一条在 current 里）：
          indoor / env_indoor / is_indoor       True = 在室内
          outdoor / is_outdoor                  True = 在室外（取反）
          current.indoor                        True = 在室内

        只认真正的布尔：字符串 "indoor"、"1" 这类一律不认 ——
        那是对方字段没定型前的半成品，猜错了比不知道更糟。
        """

        if not isinstance(state, dict):
            return None
        for key in ("indoor", "env_indoor", "is_indoor"):
            value = state.get(key)
            if isinstance(value, bool):
                return value
        if isinstance(current, dict):
            value = current.get("indoor")
            if isinstance(value, bool):
                return value
        for key in ("outdoor", "is_outdoor"):
            value = state.get(key)
            if isinstance(value, bool):
                return not value
        return None

    async def _pull_student(self, now: float) -> dict[str, Any]:
        """拉一次学生插件状态，规范化成与麦生活同一套字段。

        契约见 docs/只读状态API.md「外部日程插件联动的字段契约」。对方没实现
        get_life_state 时 _call 返回 None，这里就返回空 dict —— 调用方
        （plugin._link_cycle）会把它当成「没有信息」，保持上次注入值、
        两个周期后回落中性，与麦生活掉线完全同一套降级，不做特例。

        映射原则与麦织分支一致：拿得到就映射，拿不到留中性（0 / 空串），
        绝不替对方宣布「她醒着」或「她在活动」。
        """

        state = await self._call("get_life_state")
        if not isinstance(state, dict) or not state:
            return {}
        # 「没就绪 / 生活引擎关闭」比字段缺失更可信，先看这两个：
        if state.get("ready") is False or state.get("enabled") is False:
            return {}

        current = state.get("current") or {}
        if not isinstance(current, dict):
            current = {}
        kind = str(current.get("kind") or state.get("slot_kind") or "")
        summary = str(current.get("summary") or current.get("title") or "")

        # 睡眠：优先用 sleep_phase（与麦生活同名字段，直接复用同一张映射表），
        # 没有就退回它自己的时段 kind == sleep。
        phase = str(state.get("sleep_phase") or "")
        sleep = SLEEP_DEPTH.get(phase, -1.0)
        if sleep < 0.0 and kind == "sleep":
            phase, sleep = "light_sleep", 0.65

        activity = STUDENT_ACTIVITY.get(kind, 0.0) if kind else 0.0

        nxt = state.get("next_plan")
        next_plan = None
        if isinstance(nxt, dict):
            next_plan = {k: nxt.get(k) for k in
                         ("kind", "summary", "title", "start", "end", "location")}

        # 室内外：对方给了就记下来（带保鲜期），没给就留 None ——
        # 不猜、也不沿用上一次的猜值冒充「对方说的」。
        indoor = self._read_indoor(state, current)
        if indoor is not None:
            self._declared_indoor = indoor
            self._declared_indoor_at = now

        norm = {
            "sleep": sleep,
            "activity": activity,
            "phase": phase,
            "kind": kind,
            "summary": summary,
            "location": str(current.get("location") or state.get("location") or ""),
            "next_plan": next_plan,
            "sleep_until": str(state.get("sleep_until") or ""),
            # 对方给的精力/饥饿/心情只作参考，**不写进身体**：
            # 精力由 ATP 派生、饥饿由胃内容物与血糖派生，直传会让两套
            # 模型互相覆盖（与麦织分支同一条理由，见 _pull_weave 的注释）。
            "mood_ref": state.get("mood"),
            "energy_ref": state.get("energy"),
            # None = 对方没说，调用方保持原判（不要当成"室内"）
            "indoor": indoor,
            "behavior": None,
            "energy": 0.0,
            "hunger": 0.0,
            "mood": 0.0,
            "activity_text": summary,
            "ts": now,
            "provider": "student",
        }
        self._cache = norm
        return norm

    # ------------------------------------------------------------------
    def meal_slot_for(self, kind: str, hour: float, summary: str = "") -> str:
        """把日程的 meal 时段映射成餐段名。

        2026-11-09 修：旧实现只用 hour 反推餐段，日程里的 summary 被
        完全丢弃。于是"日程说早饭"可能端出晚饭套餐，凌晨也会端出午饭
        （截图 00:06 的「面包+鸡胸肉+汤」就是 lunch 食谱池的条目）。

        现在优先按 summary 的关键词认餐段；认不出来才退回按 hour 猜，
        并且猜的时候放宽到"早/午/晚"三档的合理区间。
        """

        text = str(summary or "").strip().lower()
        if text:
            for slot, words in MEAL_SLOT_KEYWORDS:
                for w in words:
                    if w in text:
                        return slot

        # 关键词认不出（summary 是"吃点东西""补充能量"这类）才按钟点兜底。
        if hour < 10.0:
            return "breakfast"
        if hour < 15.0:
            return "lunch"
        return "dinner"

    async def meal_trigger(self, hour: float) -> tuple[str, str, str, list]:
        """检查麦生活日程是否刚进入一个新的 meal 时段。

        返回 (餐段名, 去重键, 日程摘要, 具体食物 key 列表)。餐段名是
        breakfast/lunch/dinner 表示"该吃这一顿"；空串表示不用。去重键由调用方
        持久化 —— 只放在内存里时，重启后当天已经吃过的饭窗会被再触发一次
        （见 _restore 的注释）。摘要一并返回，是为了让日志写"日程说了什么"。
        2026-11-11 追加第 4 项：日程/场景文本里点名的具体食物（米粉、油条、
        黄焖鸡米饭……）解析成 food key，直接送到身体。旧实现只拿到
        kind=meal 就按餐段随机配餐，"点了外卖"具体吃了什么完全没落地。
        """

        if not self.enabled or not bool(getattr(self._cfg, "sync_meal", False)):
            return "", "", "", []

        if self._provider() == "weave":
            return await self._meal_trigger_weave(hour)
        if self._provider() == "student":
            return await self._meal_trigger_student(hour)

        scene = await self._call("get_current_scene")
        current = (scene or {}).get("current") or {}
        if str(current.get("kind") or "") != "meal":
            return "", "", "", []

        summary = str(current.get("summary") or "")

        # 去重键必须带日期：麦生活的日程按天排，每天的 08:00 早餐
        # start_minute/end_minute/summary 完全相同。旧键不含日期，
        # 第一天的早餐触发过一次之后，后面每一天的早餐都会被当成"同一顿"跳过。
        #
        # 日期优先用日程自带的 day 字段，它跟身体/服务器时区无关；
        # 取不到才退回墙钟日期（跨时区时可能差一天，只影响去重边界）。
        day = str(current.get("day") or "").strip()
        if not day:
            day = time.strftime("%Y-%m-%d")
        key = (
            f"{day}|{current.get('start_minute')}-{current.get('end_minute')}"
            f"-{current.get('summary')}"
        )
        if key == self._last_meal_key:
            return "", "", "", []
        self._last_meal_key = key
        slot = self.meal_slot_for("meal", hour, summary)

        # 从日程摘要里抽具体食物。摘要写"点了一份生榨米粉配油条外卖"，
        # 就解析出 米粉/油条；解析不出任何食物则返回空列表，由引擎按
        # 餐段菜谱池随机配一份（保持旧的兜底行为）。
        items = []
        try:
            items = food.parse_menu(summary, limit=6)
        except Exception:
            items = []
        return slot, key, summary, items

    # ------------------------------------------------------------------
    async def current_scene(self) -> dict[str, Any]:
        """取"当前场景"，供运动识别与天气地点使用。

        两个日程插件的 API 不同名：
          - 麦生活：get_current_scene，返回 {"current": {kind, summary, location}}
          - 麦织：  没有 get_current_scene，只有 get_life_status，
                    当前安排放在 status["current"]，文本字段叫 title 不叫 summary

        旧实现两处调用点都硬编码 get_current_scene，切到麦织后必然抛异常
        并被静默吞掉 —— 结果是"日程里写了跑步，身体不会去跑"，且无任何日志。
        这里按 provider 分派，麦生活分支保持原样，只补麦织分支。

        返回统一形状 {"current": {"kind", "summary", "location"}}，
        拿不到时返回空 dict，调用方按"没有场景信息"降级。
        """

        if self._provider() == "student":
            # 学生插件没有 get_current_scene：复用同一份 get_life_state，
            # 免得同一件事在两个方法里各解释一次字段（麦织那边当初就是这么分叉的）。
            state = await self._call("get_life_state")
            if not isinstance(state, dict) or not state:
                return {}
            cur = state.get("current") or {}
            if not isinstance(cur, dict) or not cur:
                return {}
            return {"current": {
                "kind": str(cur.get("kind") or ""),
                "summary": str(cur.get("summary") or cur.get("title") or ""),
                "location": str(cur.get("location") or state.get("location") or ""),
            }}

        if self._provider() != "weave":
            # 麦生活：原样调用，行为与改动前完全一致
            return await self._call("get_current_scene") or {}

        status = await self._call("get_life_status")
        if not isinstance(status, dict) or not status:
            return {}
        if not status.get("ready") or not status.get("enabled"):
            return {}
        current = status.get("current") or {}
        if not current:
            return {}
        # 麦织的文本字段是 title；location 可能在 current 里，也可能在顶层
        return {
            "current": {
                "kind": str(current.get("kind") or ""),
                "summary": str(current.get("title") or ""),
                "location": str(current.get("location") or status.get("location") or ""),
            }
        }

    # ------------------------------------------------------------------
    async def _meal_trigger_weave(self, hour: float) -> tuple[str, str, str, list]:
        """麦织版的三餐触发：结构对齐 meal_trigger，去重键用 plan id + start。

        麦织的 plan 自带 ISO 起止时间与唯一 id，比麦生活按"日 + 分钟"拼键更可靠。
        """

        status = await self._call("get_life_status")
        if not isinstance(status, dict) or not status.get("ready"):
            return "", "", "", []
        current = status.get("current") or {}
        if str(current.get("kind") or "") != "meal":
            return "", "", "", []

        summary = str(current.get("title") or "")
        key = f"weave|{current.get('id') or ''}|{current.get('start') or ''}"
        if key == self._last_meal_key:
            return "", "", "", []
        self._last_meal_key = key

        slot = self.meal_slot_for("meal", hour, summary)
        items: list = []
        try:
            items = food.parse_menu(summary, limit=6)
        except Exception:  # noqa: BLE001 - 解析失败就交给引擎按餐段配
            items = []
        return slot, key, summary, items

    # ------------------------------------------------------------------
    async def _meal_trigger_student(self, hour: float) -> tuple[str, str, str, list]:
        """学生插件版的三餐触发：结构对齐 meal_trigger，去重键带日期。

        学生插件的时段表按天重复（每天的 12:10 午餐摘要一字不差），
        键里不带日期第二天这一顿就会被当成「同一顿」跳过 —— 麦生活当初
        正是踩了这个坑，这里一开始就把日期带上。
        """

        state = await self._call("get_life_state")
        if not isinstance(state, dict) or not state:
            return "", "", "", []
        current = state.get("current") or {}
        if not isinstance(current, dict):
            return "", "", "", []
        if str(current.get("kind") or "") != "meal":
            return "", "", "", []

        summary = str(current.get("summary") or current.get("title") or "")
        day = str(state.get("date") or state.get("day") or "").strip()
        if not day:
            day = time.strftime("%Y-%m-%d")
        start = current.get("start") or current.get("start_minute") or ""
        end = current.get("end") or current.get("end_minute") or ""
        key = f"student|{day}|{start}-{end}|{summary}"
        if key == self._last_meal_key:
            return "", "", "", []
        self._last_meal_key = key

        slot = self.meal_slot_for("meal", hour, summary)
        items: list = []
        try:
            items = food.parse_menu(summary, limit=6)
        except Exception:  # noqa: BLE001 - 解析失败就交给引擎按餐段配
            items = []
        return slot, key, summary, items

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # 室外天气（2026-11-14 新增）
    # ------------------------------------------------------------------
    # 麦生活不暴露湿度：它的请求参数只有 temperature_2m,weather_code
    # （environment.py 的 current 字段），所以缓存里也没有湿度。而体感温度
    # 离开湿度算不准 —— 35℃ 干燥和 35℃ 潮湿是两种体验。
    # 这里直连 Open-Meteo 拿齐温湿度；经纬度暂时用北京（麦生活没公开坐标），
    # 城市可以在配置里指定。
    # 任何失败都降级为 None，绝不影响身体推进。
    # 日程摘要里的运动关键词。麦生活的 kind 没有 exercise，
    # 只能从 summary 自由文本认（"去操场跑步"/"健身房练腿"）。
    _EXERCISE_WORDS = (
        "跑步", "慢跑", "晨跑", "夜跑", "跑了", "长跑",
        "健身", "练腿", "撸铁", "举铁", "力量训练",
        "游泳", "骑车", "单车", "骑行",
        "打球", "篮球", "羽毛球", "乒乓", "排球", "足球", "网球",
        "瑜伽", "跳操", "跳绳", "拉伸", "爬山", "徒步", "散步",
        "锻炼", "运动", "热身", "有氧", "HIIT",
    )
    # 强度分档：这些是高强度，其余按中等算
    _EXERCISE_HIGH = (
        "跑步", "慢跑", "晨跑", "夜跑", "长跑", "跳绳", "HIIT",
        "游泳", "打球", "篮球", "羽毛球", "足球", "网球", "爬山",
    )

    _INDOOR_WORDS = (
        "家", "卧室", "客厅", "房间", "宿舍", "寝室", "图书馆", "教室",
        "办公室", "公司", "食堂", "餐厅", "商场", "超市", "咖啡", "书店",
        "实验室", "机房", "室内", "屋里", "床上", "沙发", "地铁", "公交",
        "医院", "厨房", "书房", "走廊", "浴室",
    )
    _OUTDOOR_WORDS = (
        "公园", "操场", "跑道", "路上", "街上", "街道", "户外", "室外",
        "骑车", "散步", "爬山", "海边", "湖边", "广场", "球场", "露天",
        "天台", "阳台", "门口", "小区", "校园", "步行", "跑步",
    )

    def declared_indoor(self) -> bool | None:
        """对方声明的室内外；没有声明或已过保鲜期时返回 None。"""

        if self._declared_indoor is None:
            return None
        if (time.time() - float(self._declared_indoor_at or 0.0)) > INDOOR_TTL:
            return None
        return bool(self._declared_indoor)

    def guess_indoor(self, location: str = "") -> bool:
        """室内外判断：对方声明优先，其次按地点关键词猜，最后沿用上次。

        顺序是有意的：学生插件按课表知道她此刻在操场还是教室，
        比我们从「操场」「教室」这些词里认准；但对方掉线后不能一直用旧值，
        所以只有保鲜期内的声明才算数（见 INDOOR_TTL）。
        """

        declared = self.declared_indoor()
        if declared is not None:
            self._last_indoor = declared
            return declared

        loc = str(location or self._location_hint or "")
        if not loc:
            return bool(self._last_indoor)
        for w in self._INDOOR_WORDS:
            if w in loc:
                self._last_indoor = True
                return True
        for w in self._OUTDOOR_WORDS:
            if w in loc:
                self._last_indoor = False
                return False
        return bool(self._last_indoor)

    def detect_exercise(self, summary: str) -> str:
        """从日程摘要认出运动种类。返回 '' 表示不是运动。

        麦生活的 kind 只有 8 种，没有 exercise，所以只能看 summary 文本。
        返回 "high" / "mid" 表示强度档，供引擎决定心率上抬幅度。
        """

        text = str(summary or "")
        if not text:
            return ""
        hit_any = False
        is_high = False
        for w in self._EXERCISE_WORDS:
            if w in text:
                hit_any = True
                if w in self._EXERCISE_HIGH:
                    is_high = True
        if not hit_any:
            return ""
        return "high" if is_high else "mid"

    async def fetch_outdoor(self, timezone: str = "Asia/Shanghai",
                            location: str = "") -> dict | None:
        """拿一次室外天气，附带室内外判断。失败返回 None。

        城市名写在配置里，插件自己解析成坐标 —— 不去同步麦生活，
        因为它的天气接口不公开、也不含湿度。
        """

        if not bool(getattr(self._cfg, "weather_enabled", True)):
            return None
        try:
            from .body import weather as wx
            city = str(getattr(self._cfg, "weather_city", "") or "").strip() or "北京"
            loc = wx.geocode_city(city)
            if not loc:
                # 城市解析不出来时退回北京，而不是干脆没有天气
                loc = wx.geocode_city("北京")
            if not loc:
                return None
            lat, lon = loc
            data = wx.fetch_weather(lat, lon, timezone=timezone,
                                    cache=self._weather_cache,
                                    refresh_seconds=float(getattr(
                                        self._cfg, "weather_refresh_seconds", 1800.0)))
            if not data:
                return None
            self._weather_cache = data
            out = dict(data)
            indoor = self.guess_indoor(location)
            out["indoor"] = indoor
            # 风寒只在室外生效：室内风速被墙体挡住，"风"这一项没有意义
            wind = float(data.get("wind_ms", 0.0)) if not indoor else 0.0
            out["wind_ms"] = wind
            out["feels_c"] = wx.feels_like(data["temp_c"], data["humidity"],
                                           wind if data["temp_c"] <= 10.0 else 0.0)
            out["load"] = wx.outdoor_load(data["temp_c"], data["humidity"], wind)
            return out
        except Exception:
            return None

    async def clock_offset(self, body_hour: float) -> float:
        """算出让身体时钟对齐麦生活环境时钟的相位差（小时）。

        返回 0.0 表示不需要对齐或取不到环境时间。差值取到 (-12, 12]，
        避免「差 23 小时」这种等价但剧烈跳变的情况。
        """

        if not self.enabled or not bool(getattr(self._cfg, "sync_clock", False)):
            return 0.0

        # 2026-11-22：麦织没有 get_environment_snapshot，但 get_life_status 里
        # 的 queried_at 就是"它那边的现在"（带时区）。两条路取同一个值即可，
        # 之前"麦织下无法对齐钟点"的判断是错的。
        if self._provider() == "student":
            st = await self._call("get_life_state")
            iso = str((st or {}).get("queried_at") or "")
        elif self._provider() == "weave":
            st = await self._call("get_life_status")
            iso = str((st or {}).get("queried_at") or "")
        else:
            snap = await self._call("get_environment_snapshot")
            iso = str((snap or {}).get("iso_time") or "")
        if not iso:
            return 0.0
        try:
            dt = datetime.fromisoformat(iso)
        except ValueError:
            return 0.0
        if dt.tzinfo is None:
            # 麦生活按本地时区给出 naive 时间；按本机时区补上，避免误判。
            dt = dt.astimezone()
        env_hour = dt.hour + dt.minute / 60.0 + dt.second / 3600.0
        delta = (env_hour - body_hour + 12.0) % 24.0 - 12.0
        # 小于 6 分钟就不动，防止每轮都微调导致 hour 抖动。
        if abs(delta) < 0.1:
            return 0.0
        return delta

    async def share(self, topic: str, motive: str, weight: float = 0.6) -> bool:
        """把一件事作为主动分享契机交给麦生活。返回是否成功。"""

        if not self.enabled or not bool(getattr(self._cfg, "share_state", False)):
            return False
        if not topic:
            return False
        result = await self._call(
            "create_proactive_opportunity",
            topic=topic[:160],
            motive=motive[:240],
            weight=weight,
        )
        return bool(isinstance(result, dict) and result.get("success"))

    def describe_for_prompt(self) -> str:
        """把身体状态压成一句可直接注入上下文的话；空串表示不注入。"""

        return self._cache.get("prompt_note", "") if self._cache else ""

    def status(self) -> dict[str, Any]:
        """联动状态，给 WebUI 用。"""

        return {
            "enabled": self.enabled,
            # provider 保持不变语义：实际生效的引擎（life/weave）
            "provider": self._provider(),
            # v1.3.2：配置里写的是 auto 还是具体值，以及是否已完成探测。
            # 面板据此区分「自动识别到的麦生活」与「手填麦织」。
            "provider_mode": self._provider_mode(),
            "provider_auto": self._provider_mode() == "auto",
            "provider_resolved": bool(self._auto_provider) if self._provider_mode() == "auto" else True,
            # 被跳过的空壳候选（应答了但没内容），排查时一眼看出为什么没连上学生插件
            "provider_hollow": self._hollow,
            "plugin_id": self._plugin_id(),
            "sync_activity": bool(getattr(self._cfg, "sync_activity", False)),
            "sync_meal": bool(getattr(self._cfg, "sync_meal", False)),
            "inject_state": bool(getattr(self._cfg, "inject_state", False)),
            "sync_clock": bool(getattr(self._cfg, "sync_clock", False)),
            "share_state": bool(getattr(self._cfg, "share_state", False)),
            "interval_seconds": float(getattr(self._cfg, "interval_seconds", 60.0)),
            "fail_count": self._fail_count,
            "last_error": self._last_error,
            "last_ok": self._last_ok,
            "sleep": float(self._cache.get("sleep") or 0.0),
            "phase": str(self._cache.get("phase") or ""),
            "kind": str(self._cache.get("kind") or ""),
            "summary": str(self._cache.get("summary") or ""),
            "activity": float(self._cache.get("activity") or 0.0),
            # v1.3.1：麦织/麦生活的"未来安排、醒来时刻、心情参考、打扰判断"
            "next_plan": self._cache.get("next_plan"),
            "sleep_until": str(self._cache.get("sleep_until") or ""),
            "mood_ref": self._cache.get("mood_ref"),
            "energy_ref": self._cache.get("energy_ref"),
            "behavior": self._cache.get("behavior"),
            # v1.5.0：对方声明的室内外（过期即 None）。面板据此区分
            # 「日程说她在操场」与「我们按地点猜的」。
            "indoor": self.declared_indoor(),
            # declared = 对方说的（保鲜期内）；guessed = 我们按地点猜的
            "indoor_source": ("declared" if self.declared_indoor() is not None else "guessed"),
        }
