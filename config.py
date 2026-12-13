"""麦麦身体插件的配置模型。"""

from typing import Literal

from pydantic import field_validator, model_validator
from maibot_sdk import Field, PluginConfigBase


# ---- 界面风格的中文枚举 ↔ 内部 token -------------------------------------
# 配置值用中文（下拉框直接显示中文）；存档/代码内部一律用英文 token，
# 边界处经 *_token() 翻译。旧版英文值由 *_normalize() 归一化，不会丢。

_STYLE_LEGACY = {"poster": "大字报", "monitor": "监护仪", "journal": "暖纸手账", "band": "旧版手环"}
_SIZE_LEGACY = {"large": "标准", "compact": "紧凑"}


def style_normalize(value: object) -> str:
    """配置读入前的归一化：旧英文值翻成中文，不认识的回落默认。"""
    text = str(value or "").strip()
    if text in _STYLE_LEGACY:
        return _STYLE_LEGACY[text]
    return text if text in _STYLE_LEGACY.values() else "大字报"


def size_normalize(value: object) -> str:
    text = str(value or "").strip()
    if text in _SIZE_LEGACY:
        return _SIZE_LEGACY[text]
    return text if text in _SIZE_LEGACY.values() else "标准"


def style_token(value: object) -> str:
    """中文风格名 → 内部 token（poster / monitor / journal / band），非法值按 poster。"""
    token = {v: k for k, v in _STYLE_LEGACY.items()}.get(str(value or "").strip())
    return token or "poster"


def size_token(value: object) -> str:
    """中文尺寸名 → 内部 token（large / compact），非法值按 large。"""
    return {"标准": "large", "紧凑": "compact"}.get(str(value or "").strip(), "large")


class PluginSectionConfig(PluginConfigBase):
    """插件基础配置。"""

    __ui_label__ = "插件"
    __ui_icon__ = "package"
    __ui_order__ = 0

    enabled: bool = Field(
        default=True,
        description="是否启用插件",
        json_schema_extra={"label": "启用插件", "order": 1},
    )
    config_version: str = Field(
        default="1.5.0",
        description="配置版本，请勿手动修改",
        json_schema_extra={"label": "配置版本", "disabled": True, "order": 0},
    )


class SimConfig(PluginConfigBase):
    """仿真参数。"""

    __ui_label__ = "仿真与存档"
    __ui_icon__ = "activity"
    __ui_order__ = 1

    dt: float = Field(
        default=10.0,
        description="单步仿真秒数；实测 30 秒以上数值发散，不要超过 20",
        json_schema_extra={"label": "仿真步长（秒）", "group": "时间推进", "order": 0},
    )
    speed: float = Field(
        default=1.0,
        description="时间流速倍率，1.0 表示与现实同步",
        json_schema_extra={"label": "时间流速倍率", "group": "时间推进", "order": 1},
    )
    follow_system_clock: bool = Field(
        default=True,
        description="用系统时间校准身体钟点；不依赖日程插件，关掉后钟点只按仿真时长推进（会越来越偏）",
        json_schema_extra={"label": "跟随系统时钟", "group": "时间推进", "order": 2},
    )
    catch_up_max_hours: float = Field(
        default=8.0,
        description="启动时最多补算多少小时的离线时间",
        json_schema_extra={"label": "离线补算上限（小时）", "group": "存储与采样", "order": 0},
    )
    autosave_seconds: float = Field(
        default=30.0,
        description="自动存档间隔（现实秒），0 表示不自动存档",
        json_schema_extra={"label": "自动存档间隔（秒）", "group": "存储与采样", "order": 1},
    )
    history_limit: int = Field(
        default=2200,
        description="内存中保留的采样点数量，每 60 仿真秒一个点",
        json_schema_extra={"label": "采样点保留数量", "group": "存储与采样", "order": 2},
    )
    seed: int = Field(
        default=20261106,
        description="随机种子，决定每天的食谱；改动会改变进食记录",
        json_schema_extra={"label": "随机种子", "group": "存储与采样", "order": 3},
    )


# 设计说明（不上屏，仅维护者可见）：
# 睡眠窗口与唤醒行为都在这里调。夜里被消息唤醒后，需要连续安静一段时间
# 才会重新入睡（见 wake_hold_minutes），避免一条消息就把整夜睡眠打断。
class SleepConfig(PluginConfigBase):
    """睡眠。默认23:00-7:00，被吵醒需要重新入睡。"""

    __ui_label__ = "睡眠"
    __ui_icon__ = "moon"
    __ui_order__ = 2

    start_hour: float = Field(
        default=23.0,
        description="每晚几点开始该睡（0-24 的小时数，可带小数如 23.5 表示 23:30）",
        json_schema_extra={"label": "入睡时刻", "group": "作息窗口", "order": 0},
    )
    end_hour: float = Field(
        default=7.0,
        description="每晚几点醒来（0-24 的小时数）。窗口可以跨零点",
        json_schema_extra={"label": "醒来时刻", "group": "作息窗口", "order": 1},
    )
    wake_on_message: bool = Field(
        default=True,
        description=(
            "有人发消息就把她叫醒。关闭后消息不会打断睡眠；"
            "开启日程插件联动时不生效（以日程为准）"
        ),
        json_schema_extra={"label": "消息唤醒", "group": "被消息打扰时", "order": 1},
    )
    wake_hold_minutes: float = Field(
        default=10.0,
        description=(
            "被消息唤醒后，要连续安静多少分钟才重新入睡。"
            "期间再来消息会重新计时；重新入睡一律从浅睡开始"
        ),
        json_schema_extra={"label": "重新入睡等待（分钟）", "group": "被消息打扰时", "order": 0},
    )
    block_while_asleep: bool = Field(
        default=False,
        description=(
            "睡着时完全不响应任何消息（消息被拦下，不进入后续处理）。"
            "开启日程插件联动时该开关无效——那种情况以日程为准"
        ),
        json_schema_extra={"label": "睡眠中不响应消息", "group": "被消息打扰时", "order": 2},
    )


# 设计说明（不上屏，仅维护者可见）：
# 双相位机，默认关闭。关闭时不推进周期、不产生疼痛，WebUI 与 /body 卡片
# 也不显示任何相关字段 —— 这套机制对不需要它的使用者来说是纯噪音。
# 依据 LIFE.apk 原作的双相位：MenstrualPhase 与 UterusPhase 两套并列枚举。
# 「上次月经第一天」是现实日历锚点，填了就按日历算相位，留空则从启用那刻累加。
    # 强制睡眠：连续清醒过久会睡过去。原先这三项误放在 ExerciseConfig 里，
    # 而 plugin.py 一直从 sleep 段读 —— UI 上改的值从未生效，2026-11-15 移回。
    force_sleep_after_hours: float = Field(
        default=20.0,
        description=(
            "连续清醒超过多少小时会强制睡过去（微睡眠）。"
            "依据：睡眠剥夺会使不可抗拒的睡眠发作频率上升。"
            "设为 0 关闭该机制"
        ),
        json_schema_extra={"label": "强制入睡阈值（小时）", "group": "睡眠与强制入睡", "order": 0},
    )
    force_sleep_hours: float = Field(
        default=6.0,
        description="被强制睡着后持续多久才自然醒（补偿性睡眠）",
        json_schema_extra={"label": "强制睡眠时长（小时）", "group": "睡眠与强制入睡", "order": 1},
    )
    force_sleep_wakeable: bool = Field(
        default=True,
        description=(
            "强制睡眠期间能否被消息叫醒。开启时被叫醒后精力会明显下降、"
            "像宿醉一样糊；关闭时消息叫不醒，只能等自然醒"
        ),
        json_schema_extra={"label": "强制睡眠可叫醒", "group": "睡眠与强制入睡", "order": 2},
    )

class CycleConfig(PluginConfigBase):
    """月经周期。默认关闭，关闭时不产生任何效果。"""

    __ui_label__ = "月经周期"
    __ui_icon__ = "calendar-heart"
    __ui_order__ = 3

    enabled: bool = Field(
        default=False,
        description=(
            "启用月经周期双相位机（卵泡/排卵/黄体 + 增殖/分泌/行经）。"
            "开启后会产生雌激素与孕激素的周期曲线，并可能引起痛经、PMS；"
            "关闭时这些都不发生，界面也不显示相关条目"
        ),
        json_schema_extra={"label": "启用月经周期", "group": "基本", "order": 2},
    )
    cycle_length: float = Field(
        default=28.0,
        description="个人周期长度（天）。低于 18 或高于 45 会被限制到该范围",
        json_schema_extra={"label": "周期长度（天）", "group": "基本", "order": 0},
    )
    period_length: float = Field(
        default=5.0,
        description="行经持续天数",
        json_schema_extra={"label": "行经天数", "group": "基本", "order": 1},
    )
    pain_enabled: bool = Field(
        default=True,
        description=(
            "行经时是否产生痛经。关闭后仍有激素周期与相位变化，但不会有疼痛"
        ),
        json_schema_extra={"label": "产生痛经", "group": "基本", "order": 3},
    )
    last_period_date: str = Field(
        default="",
        description=(
            "最近一次月经开始的那天——就是这次流血的第一天，填 2026-11-05 这种格式。\n"
            "填了之后，「今天是周期第几天」由 今天 − 这个日期 算出来，能和现实日历对上；"
            "改了立即重算，不用等下一个周期。\n"
            "不记得、不想记、或者不需要它跟日历对齐，就留空："
            "留空时周期从你启用这项功能的那一刻开始自己累加，功能一样能跑，只是不对日历"
        ),
        # 面板只渲染 placeholder（框内灰字）与 hint（下方小字），
        # description 不上屏 —— 所以格式示例必须写在 placeholder 里。
        json_schema_extra={
            "label": "上次月经开始日期（可留空）",
            "group": "现实日历（可选）",
            "order": 0,
            "placeholder": "2026-01-01",
            "hint": "填最近一次月经开始那天，如 2026-01-01 或 2026/01/01；留空则从启用那一刻开始累加",
        },
    )


# 设计说明（不上屏，仅维护者可见）：
# 日程插件的 kind 里没有 exercise（麦生活 8 种，麦织 10 种），
# 没有 exercise —— 运动只能从日程摘要的自由文本里认（"去操场跑步"）。
# 认出来之后是否真的运动由身体自己判断：外面暴晒、刮风、正在痛经、
# 熬夜欠着睡眠债、精力不够，都不该硬跑。这是刻意的：日程插件的日程是 LLM
# 编的，不该直接支配身体。
class ExerciseConfig(PluginConfigBase):
    """运动。根据日程插件判断，是否真进行运动受具体天气和身体情况影响。"""

    __ui_label__ = "运动"
    __ui_icon__ = "activity"
    __ui_order__ = 4

    enabled: bool = Field(
        default=True,
        description="是否根据日程摘要自动进入运动状态（身体条件不合适时会拒绝）",
        json_schema_extra={"label": "启用日程运动", "group": "运动", "order": 4},
    )
    max_minutes: float = Field(
        default=45.0,
        description="单次运动最长持续分钟数。真实运动不会连续跑几小时",
        json_schema_extra={"label": "单次最长（分钟）", "group": "运动", "order": 0},
    )
    interval_minutes: float = Field(
        default=15.0,
        description=(
            "运动节奏：跑多久歇多久。真实跑步是间歇的，"
            "不是一口气 60 分钟不停。填 15 表示每跑约 15 分钟歇一段"
        ),
        json_schema_extra={"label": "间歇节奏（分钟）", "group": "运动", "order": 1},
    )
    min_energy: float = Field(
        default=55.0,
        description=(
            "运动所需的最低有效精力（0-100）。有效精力 = 当前精力 − 睡眠债扣分。"
            "低于这个值就不运动 —— 熬夜后第二天不该去跑步。调低会让她更常运动"
        ),
        json_schema_extra={"label": "运动最低精力", "group": "运动", "order": 2},
    )
    min_sleep_hours: float = Field(
        default=6.0,
        description="昨晚睡眠少于这个小时数时不运动（熬夜次日不晨跑）",
        json_schema_extra={"label": "最低睡眠时长（小时）", "group": "运动", "order": 3},
    )
    auto_per_week: float = Field(
        default=4.0,
        description=(
            "自己安排运动的频率（次/周）。0 = 只在你/日程要求时才运动（v1.3.1 的行为）。"
            "填 4 表示每周自己安排 4 次，程式按周一/周四力量、周日瑜伽、其余有氧轮换。"
            "这项存在的原因：「有氧运动/力量训练/健身爱好者/久坐」四项生活习惯"
            "没有它永远判不出来"
        ),
        json_schema_extra={"label": "自主运动频率（次/周）", "group": "日常锻炼", "order": 0},
    )


class SpeechConfig(PluginConfigBase):
    """主动播报。"""

    __ui_label__ = "主动播报"
    __ui_icon__ = "message-circle"
    __ui_order__ = 5

    # 2026-11-19：这两个字段目前**没有任何代码消费**（全包零读取点，见开发备忘）。
    # 与其让用户改了没反应，不如整段从面板隐藏（hidden），不占界面也不误导。
    # 字段本身保留在配置模型里，将来实现时把 hidden 去掉即可。
    proactive_enabled: bool = Field(
        default=False,
        description=(
            "当前版本尚未实现：开启后不会有任何行为。"
            "保留此字段是为将来的「身体自述主动播报」预留接口，"
            "届时会另行说明触发条件与频率。"
        ),
        json_schema_extra={"label": "允许主动播报（未实现）", "group": "主动播报",
                           "order": 1, "hidden": True},
    )
    min_interval_minutes: float = Field(
        default=120.0,
        description="预留给将来的主动播报；当前未实现，改它不会有任何效果。",
        json_schema_extra={"label": "播报最小间隔（分钟，未实现）", "group": "主动播报",
                           "order": 0, "hidden": True},
    )


class RescueConfig(PluginConfigBase):
    """濒死急救。默认关闭，开启后根据身体健康状态决定是否就医，就医过程中会影响回复功能。"""

    __ui_label__ = "急救"
    __ui_icon__ = "heart-pulse"
    __ui_order__ = 6

    enabled: bool = Field(
        default=False,
        description=(
            "濒死时自动送医急救。默认关闭：关闭后身体不会死，也不触发送医，只会在濒死线上徘徊，"
            "靠自愈与休养恢复。需要自动送医再手动打开"
        ),
        json_schema_extra={"label": "启用自动送医", "group": "送医与住院", "order": 5},
    )
    threshold: float = Field(
        default=25.0,
        description="健康低于多少算濒死（0~100）",
        json_schema_extra={"label": "濒死健康阈值", "group": "送医与住院", "order": 0},
    )
    critical_seconds: float = Field(
        default=600.0,
        description="濒死持续多少仿真秒才触发送医；0 表示一跌破就送",
        json_schema_extra={"label": "濒死持续判定（秒）", "group": "送医与住院", "order": 1},
    )
    stay_hours: float = Field(
        default=6.0,
        description="住院时长（仿真小时），期间身体被支持治疗拉回正常区间",
        json_schema_extra={"label": "住院时长（小时）", "group": "送医与住院", "order": 2},
    )
    restore_health: float = Field(
        default=74.0,
        description="出院时被恢复到多少健康值（0~100）",
        json_schema_extra={"label": "出院恢复健康值", "group": "送医与住院", "order": 3},
    )
    silent_hours: float = Field(
        default=0.0,
        description=(
            "住院期间是否完全不响应消息：填仿真小时数，例如 6 表示住院前 6 小时内"
            "对任何消息都不回复；0 表示不拦截，正常聊天"
        ),
        json_schema_extra={"label": "住院静默时长（小时）", "group": "送医与住院", "order": 4},
    )


class LinkConfig(PluginConfigBase):
    """与日程插件（麦生活 / 麦织 / 新日程插件）联动。关闭时本插件独立运行。

    联动对象默认由 auto 自动识别，不必手填 life / weave；启用联动后需要重启一次
    MaiBot 本体才会真正开始拉取。
    """

    __ui_label__ = "日程联动"
    __ui_icon__ = "link"
    __ui_order__ = 7

    enabled: bool = Field(
        default=False,
        description=(
            "总开关：开启后才与日程插件（麦生活 / 麦织 / 新日程插件）联动。关闭时两边互不影响，"
            "身体按自己的时钟独立运行。默认关闭，避免在没装日程插件时白跑联动逻辑"
        ),
        json_schema_extra={"label": "启用联动", "group": "连接", "order": 2},
    )
    provider: str = Field(
        default="auto",
        description=(
            "联动对象，一般不用改，保持 auto 即可。\n"
            "auto（默认）：自动识别——启动后依次探测麦生活与麦织，谁在响应就连谁，"
            "不必再操心装的是哪一个；两个都装时优先麦生活；一个都没探测到时每 5 分钟重试，"
            "所以日程插件晚于身体插件启动也能自动接上。\n"
            "life：只用麦生活（mai-life）；weave：只用麦织（MaiWeave）；\n"
            "student：只用新日程插件（尚未发布）。\n"
            "它还没有对外只读接口，选它时作息拉不到、面板会如实显示\n"
            "「取不到状态」；它实现 get_life_state 之后无需改动本插件即可接上。\n"
            "手动填 life/weave 时严格按填写值执行，填错不会被静默切换，"
            "「麦麦此刻的身体」顶部状态栏会如实显示「取不到状态」而不是假装连上。"
        ),
        json_schema_extra={"label": "日程引擎（默认自动，一般不用改）", "group": "连接", "order": 0},
    )
    sync_activity: bool = Field(
        default=True,
        description=(
            "作息驱动身体：用日程插件的睡眠阶段与当前活动，"
            "调整心率、体温与血压的昼夜基线（睡着她就不会是白天的代谢水平）"
        ),
        json_schema_extra={"label": "同步作息", "group": "同步开关", "order": 0},
    )
    sync_meal: bool = Field(
        default=True,
        description=(
            "三餐跟日程走：日程里的 meal 时段开始时才吃饭，"
            "不再用本插件内置的 7:30/12:30/18:30 三个固定饭点"
        ),
        json_schema_extra={"label": "同步三餐", "group": "同步开关", "order": 1},
    )
    inject_state: bool = Field(
        default=False,
        description=(
            "身体状态影响对话：在日程插件请求模型前，把当前体征作为一段话注入上下文。"
            "这条会增加 token 消耗（每次请求多几十到一两百 token）"
        ),
        json_schema_extra={"label": "体征注入对话", "group": "同步开关", "order": 2},
    )
    sync_clock: bool = Field(
        default=False,
        description=(
            "时钟对齐：以日程插件的环境时间为准，避免两边对「现在几点」判断不一致。"
            "麦生活与新日程插件支持，麦织不支持（它没有环境快照接口）。"
            "关闭时身体用自己的仿真时钟"
        ),
        json_schema_extra={"label": "时钟对齐", "group": "同步开关", "order": 3},
    )
    inject_reply_to_replyer: bool = Field(
        default=True,
        description=(
            "回复侧也带上身体：在回复器请求模型前，把一句身体摘要（约五六十字）追加进回复要求。\n"
            "关闭后只有规划侧能看到身体状态，回复模型不知道她此刻的身体——"
            "容易出现「我不饿」而血糖其实很低这类打架"
        ),
        json_schema_extra={"label": "回复侧也带身体摘要", "group": "同步开关", "order": 5},
    )
    inject_private: bool = Field(
        default=True,
        description="私聊里把身体状态注入模型（规划侧与回复侧共用）",
        json_schema_extra={"label": "私聊注入身体", "group": "同步开关", "order": 6},
    )
    inject_group: bool = Field(
        default=False,
        description=(
            "群聊里把身体状态注入模型（规划侧与回复侧共用）。默认关闭："
            "群里提到心率、胃口这类细节容易显得怪，需要时再开"
        ),
        json_schema_extra={"label": "群聊注入身体", "group": "同步开关", "order": 7},
    )
    share_state: bool = Field(
        default=False,
        description=(
            "住院或首次进入濒危时，把这件事交给麦生活，让它有由头主动来找你说话。"
            "每件事只发一次，出院不补发。这是本插件对麦生活唯一的一个写接口，"
            "不会给模型注入任何内容；麦织没有对应接口，开启后静默跳过"
        ),
        json_schema_extra={"label": "病危时通知麦生活", "group": "同步开关", "order": 4},
    )
    interval_seconds: float = Field(
        default=60.0,
        description=(
            "向日程插件取状态的间隔（现实秒）。跨进程调用有往返开销，不建议低于 30 秒"
        ),
        json_schema_extra={"label": "联动轮询间隔（秒）", "group": "连接", "order": 1},
    )
    # 2026-11-15 删除 host_plugin_id：插件 ID 由 provider 决定
    # （life → maibot-community.mai-life，weave → ilworkcn.maiweave），
    # 留一个空的只读输入框只会造成"要和日程引擎一起填吗"的误解。
    # 2026-11-23：provider=auto 时 ID 改由探测得出（见 link.ensure_provider），
    # 仍然不需要使用者填。link.py 保留 getattr 读取该键作为人工兜底：
    # 老配置文件里残留它不会报错，填了则优先于自动探测。
    weather_enabled: bool = Field(
        default=True,
        description=(
            "抓取室外天气（温度与湿度），用来驱动体温、出汗与体感。"
            "数据来自 Open-Meteo，每 30 分钟一次，断网时沿用上次结果"
        ),
        json_schema_extra={"label": "抓取室外天气", "group": "天气", "order": 2},
    )
    weather_city: str = Field(
        default="北京",
        description=(
            "天气查询城市名，中文即可（北京 / 上海 / 南宁）。"
            "插件会自己把城市名解析成坐标，不需要填经纬度。"
            "留空或解析失败时退回北京"
        ),
        json_schema_extra={"label": "天气城市", "group": "天气", "order": 0},
    )
    weather_refresh_seconds: float = Field(
        default=1800.0,
        description="天气刷新间隔（秒）。默认 30 分钟，不要设得太短以免频繁请求",
        json_schema_extra={"label": "天气刷新间隔（秒）", "group": "天气", "order": 1},
    )


class FeedingConfig(PluginConfigBase):
    """聊天喂食。只影响是否能通过对话额外投喂，开启后调用utils模型理解食物成分。"""

    __ui_label__ = "聊天喂食"
    __ui_icon__ = "utensils"
    __ui_order__ = 8

    enabled: bool = Field(
        default=False,
        description=(
            "允许麦麦在聊天里被喂东西：你随口说「我点了外卖」「给你买了奶茶」，"
            "她可以把这件事真的吃进身体里，而不是只在嘴上答应。默认关闭，需要时手动打开"
        ),
        json_schema_extra={"label": "允许聊天喂食", "group": "聊天喂食", "order": 0},
    )
    trust_private_only: bool = Field(
        default=False,
        description="只在私聊里认喂食。群聊人多，容易变成表演赛，默认不限制但可以打开",
        json_schema_extra={"label": "仅私聊认喂食", "group": "聊天喂食", "order": 1},
    )


class ExcretionConfig(PluginConfigBase):
    """排泄。关掉某一项只影响「事件记录与聊天里看到的」，体液与残渣的守恒计算照常进行。"""

    __ui_label__ = "排泄"
    __ui_icon__ = "droplet"
    __ui_order__ = 9

    show_urination: bool = Field(
        default=True,
        description=(
            "是否记录排尿事件。关闭后不再产生「排尿」记录，"
            "但水的出入量仍按生理计算，不会影响脱水/渗透压等指标"
        ),
        json_schema_extra={"label": "记录排尿事件", "group": "排泄记录", "order": 0},
    )
    show_stool: bool = Field(
        default=True,
        description=(
            "是否记录排便事件。关闭后不再产生「排便」记录，"
            "结肠残渣仍按摄入量累积，不会影响消化相关的数字"
        ),
        json_schema_extra={"label": "记录排便事件", "group": "排泄记录", "order": 1},
    )


class ConflictConfig(PluginConfigBase):
    """体感冲突校正：胃已排空但不饿时，补一句校正，免得模型把「胃空」说成「饿」。

    只在冲突时说话，平时不占上下文。默认开启。
    """

    __ui_label__ = "体感冲突校正"
    __ui_icon__ = "shield-check"
    __ui_order__ = 11

    enabled: bool = Field(
        default=True,
        description="胃已排空但不饿时补一句校正，免得模型把「胃空」说成「饿」。只在冲突时生效。",
        json_schema_extra={"label": "启用冲突校正", "order": 0},
    )
    hunger_floor: float = Field(
        default=65.0,
        description="饥饿低于此值才算「不饿」；超过它说明确实饿了，本来就一致，不校正。",
        json_schema_extra={"label": "饥饿判定上限", "order": 1},
    )
    gastric_idle_ml: float = Field(
        default=150.0,
        description="胃内容物低于这个体积才算「已排空」。",
        json_schema_extra={"label": "胃排空判定（mL）", "order": 2},
    )


class EmotionConfig(PluginConfigBase):
    """情绪感知（v1.2.5，实验性）：分析麦麦自己说的话，把情绪写进身体。

    不调用任何模型、不消耗 token、不联网 —— 纯本机词典判定（约 0.75 MB）。
    """

    __ui_label__ = "情绪感知（实验性）"
    __ui_icon__ = "smile"
    __ui_order__ = 10

    enabled: bool = Field(
        default=False,
        description=("开启后，插件会分析麦麦自己说出的每句话，把情绪写进身体。"
                     "不消耗模型 token、不联网。判定基于内置情感词典，"
                     "反讽与新梗可能判错。"),
        json_schema_extra={"label": "启用情绪感知", "order": 0},
    )
    scale: float = Field(
        default=1.0,
        description="情绪强度倍率。1.0 为标定值；调大更敏感，调小更迟钝。",
        json_schema_extra={"label": "强度倍率", "order": 1},
    )
    max_valence: float = Field(
        default=60.0,
        description="单句最多能写入多少情绪。越小越不容易被一句话带跑。",
        json_schema_extra={"label": "单句上限", "order": 2},
    )
    min_chars: int = Field(
        default=4,
        description="短于这个字数的句子不判（太短没有足够信息）。",
        json_schema_extra={"label": "最短字数", "order": 3},
    )
    cooldown_seconds: float = Field(
        default=3.0,
        description="两次判定之间的最小间隔（秒），防止连续短消息把情绪叠爆。",
        json_schema_extra={"label": "判定间隔（秒）", "order": 4},
    )


class BloodConfig(PluginConfigBase):
    """血液（v1.4.0）：血容量、红细胞生成、铁与血小板。

    血容量由血浆量与红细胞量共同决定。血浆量跟总体水走（守恒），
    红细胞量是独立状态 —— 失血时红细胞要靠骨髓几周才能补回来，
    混成一个量就表达不出"失血后 Hb 慢慢降、补液后反而被稀释"。
    """

    __ui_label__ = "血液"
    __ui_icon__ = "droplet"
    __ui_order__ = 12

    enabled: bool = Field(
        default=True,
        description=(
            "启用血液系统：血浆量/红细胞量分账、血红蛋白与红细胞压积、"
            "促红素驱动的红细胞生成、铁储备与吸收、血小板与凝血。"
            "关闭后这些字段不再推进（界面仍显示，但相当于冻结）"
        ),
        json_schema_extra={"label": "启用血液系统", "group": "基本", "order": 0},
    )
    accident_per_day: float = Field(
        default=0.03,
        description=(
            "每日发生一次意外出血的概率（0 = 永不）。默认 0.03 约合每月一次，"
            "单次失血上限 350 mL（约 9% 血容量，I 级失血，不会休克）。"
            "调到 0 即只有经期失血"
        ),
        json_schema_extra={"label": "意外出血概率（/天）", "group": "失血", "order": 0},
    )
    accident_max_ml: float = Field(
        default=350.0,
        description=(
            "单次意外出血上限（mL）。真人 I 级失血（<15% 血容量）不引起生命体征"
            "改变；超过 750 mL 才进入 II 级。默认值刻意留在 I 级，避免随机事件把人打垮"
        ),
        json_schema_extra={"label": "单次出血上限（mL）", "group": "失血", "order": 1},
    )
    menstrual_gain: float = Field(
        default=1.0,
        description=(
            "经血量的倍率（仅月经周期开启时有效）。人群经血中位数约 35 mL/周期，"
            ">80 mL 属月经过多。0 表示不因行经失血（仅激素周期仍照常）"
        ),
        json_schema_extra={"label": "经血量倍率", "group": "失血", "order": 2},
    )


class ImmuneConfig(PluginConfigBase):
    """免疫（v1.4.0）：白细胞三分类、感染-炎症-发热闭环、生病行为。

    白细胞只建三类（中性粒/淋巴/单核）：不同病原的应答方向不同，
    细菌升中性粒、病毒升淋巴；再往下的亚群对本模型没有增量。
    """

    __ui_label__ = "免疫"
    __ui_icon__ = "shield"
    __ui_order__ = 13

    enabled: bool = Field(
        default=True,
        description=(
            "启用免疫系统：白细胞三分类计数、感染（自限曲线）、IL-6 与 CRP "
            "两级延迟、发热调定点、生病行为（乏力/没胃口/心境低）"
        ),
        json_schema_extra={"label": "启用免疫系统", "group": "基本", "order": 0},
    )
    infection_per_day: float = Field(
        default=0.012,
        description=(
            "每日发生一次感染的基础概率。成年常见呼吸道感染约 2~4 次/年，"
            "0.012 约合 4.4 次/年；实际概率还会按免疫张力（睡眠/应激/运动/膳食）"
            "与感染后短期抵抗上下浮动。0 = 永不感染"
        ),
        json_schema_extra={"label": "感染概率（/天）", "group": "感染", "order": 0},
    )
    fever_gain: float = Field(
        default=1.0,
        description="发热幅度倍率。1.0 时一般感染升至 37.8~38.5 ℃；调低更温和",
        json_schema_extra={"label": "发热幅度倍率", "group": "感染", "order": 1},
    )
    immune_sensitivity: float = Field(
        default=1.0,
        description=(
            "免疫张力对易感性的影响强度。1.0 = 按文献方向：睡眠不足/慢性应激降低、"
            "规律运动与良好膳食提高；0 = 完全不受这些因素影响"
        ),
        json_schema_extra={"label": "易感性强度", "group": "感染", "order": 2},
    )


class PharmaConfig(PluginConfigBase):
    """药品与药代动力学（v1.5.0）：常见药、血药浓度一室室模型、医院开药与自购找药。

    疗效硬规则：抗病毒药只对病毒性感染有效、抗生素只对细菌性感染有效；
    解热镇痛只压症状不改变病程。医院诊断必定正确、开的药必定对症、
    医保后费用很低、不多开；自己找药按「久病成医」熟练度掷骰子，
    失败会买错药（不对症、无疗效）。
    """

    __ui_label__ = "药品用药"
    __ui_icon__ = "pill"
    __ui_order__ = 13

    enabled: bool = Field(
        default=True,
        description=(
            "启用药物系统：常见药目录、血药浓度（吸收-消除）、对症退热与"
            "对因清除、医院开药与自购找药（久病成医）"
        ),
        json_schema_extra={"label": "启用药品用药", "group": "基本", "order": 0},
    )
    self_med_ratio: float = Field(
        default=0.50,
        description=(
            "生病申请用药时选择「自己找药（药店自购）」的比例（0~1），"
            "其余去医院。医院必定对症；自购按久病成医熟练度掷骰子，"
            "可能买错药"
        ),
        json_schema_extra={"label": "自购找药比例", "group": "用药行为", "order": 0},
    )


class NutritionConfig(PluginConfigBase):
    """膳食营养结构（v1.4.0）：供能比、膳食纤维、钾钙铁维C、膳食质量分。

    推荐量取成年女性：蛋白 1.0 g/kg、脂肪供能 20%~30%、碳水 50%~65%、
    纤维 25 g、钾 2000 mg、钙 800 mg、铁 18 mg、维C 100 mg、钠 <2000 mg。
    评分口径参照 HEI-2015 的思路（对齐推荐量给分），不是自创阈值。
    """

    __ui_label__ = "膳食营养"
    __ui_icon__ = "apple"
    __ui_order__ = 14

    enabled: bool = Field(
        default=True,
        description=(
            "启用膳食营养结构：按日累计能量与三大供能比、纤维、钾/钙/铁/维C/钠，"
            "算出 0~100 的膳食质量分与缺乏项标记。分数会喂给习惯判定、"
            "铁吸收与免疫张力"
        ),
        json_schema_extra={"label": "启用膳食营养", "group": "基本", "order": 0},
    )
    height_cm: float = Field(
        default=162.0,
        description=(
            "身高（cm），只用于把体重折算成 BMI —— 不影响任何生理计算。"
            "BMI 判定用中国标准：<18.5 偏瘦、18.5~23.9 正常、24~27.9 超重、≥28 肥胖"
        ),
        json_schema_extra={"label": "身高（cm）", "group": "身体参数", "order": 0},
    )
    reference_weight_kg: float = Field(
        default=55.0,
        description=(
            "派生体重的起点（kg）。体重 = 这个值 + 累计能量盈亏 ÷ 7700。"
            "它只用于 BMI 与「超重/肥胖」判定，不参与血糖、血容量等任何计算"
        ),
        json_schema_extra={"label": "参考体重（kg）", "group": "身体参数", "order": 1},
    )
    junk_share_threshold: float = Field(
        default=0.30,
        description=(
            "「垃圾食品成瘾」的能量占比门槛。高油/高钠/高糖食物（见 "
            "body/nutrient_profile.py 的三条判据）提供的能量超过这个比例、"
            "且连续 3 天以上，才判为成瘾"
        ),
        json_schema_extra={"label": "垃圾食品占比门槛", "group": "判定", "order": 0},
    )


class HabitsConfig(PluginConfigBase):
    """生活习惯（v1.4.0）：从状态反推，不是选项。

    16 项（9 正向 / 7 负向）全部由生理状态判定，**零副作用** ——
    判定结果只用于展示与提示注入，不会反过来改变任何生理量。
    """

    __ui_label__ = "生活习惯"
    __ui_icon__ = "list-checks"
    __ui_order__ = 15

    enabled: bool = Field(
        default=True,
        description=(
            "启用生活习惯判定：松弛/瑜伽/冥想/规律睡眠/适量饮水/健康饮食/"
            "有氧运动/力量训练/健身爱好者 + 营养不良/脱水/超重/肥胖/久坐/"
            "垃圾食品成瘾/工作狂。判定纯读状态，不产生任何生理后果"
        ),
        json_schema_extra={"label": "启用习惯判定", "group": "基本", "order": 0},
    )
    relax_stress_max: float = Field(
        default=35.0,
        description=(
            "「放松状态」的压力上限。清醒、压力低于此值、心率不高、且未在运动，"
            "持续一段时间就判为处于放松状态（冥想/松弛由此反推）"
        ),
        json_schema_extra={"label": "放松压力上限", "group": "判定阈值", "order": 0},
    )
    aerobic_week_min: float = Field(
        default=150.0,
        description="「有氧运动」的每周分钟门槛。150 分钟/周是 WHO 2020 活动指南的下限量级",
        json_schema_extra={"label": "有氧周门槛（分钟）", "group": "判定阈值", "order": 1},
    )
    strength_week_sessions: int = Field(
        default=2,
        description="「力量训练」的每周次数门槛。2 次/周是抗阻训练的常见最低建议",
        json_schema_extra={"label": "力量周次数", "group": "判定阈值", "order": 2},
    )
    inject_prompt: bool = Field(
        default=True,
        description=(
            "是否把当前命中的生活习惯写进身体提示词。开启后模型会知道自己"
            "「这周有 3 天在熬夜」或「最近钙摄入偏低」，便于自然地说出来"
        ),
        json_schema_extra={"label": "注入提示词", "group": "提示词", "order": 0},
    )


class CardConfig(PluginConfigBase):
    """「/body」健康手环卡片的外观。只影响聊天里那张 PNG，不影响网页。"""

    __ui_label__ = "健康手环卡片"
    __ui_icon__ = "image"
    __ui_order__ = 9

    style: Literal["大字报", "监护仪", "暖纸手账", "旧版手环"] = Field(
        default="大字报",
        description=(
            "「/body」卡片版式，四选一：\n"
            "大字报（默认：纸白墨黑、巨型数字、粗黑线）、"
            "监护仪（深色底、等宽数字、细线分区）、"
            "暖纸手账（暖纸底、衬线标题、编号分区）、"
            "旧版手环（v1.4.1 的仪表盘版式，固定深色配色）。\n"
            "每种风格自带配色，不再单独指定亮 / 暗。"
        ),
        json_schema_extra={"label": "卡片风格", "group": "外观", "order": 0},
    )

    @field_validator("style", mode="before")
    @classmethod
    def _style_compat(cls, value: object) -> str:
        return style_normalize(value)

    size: Literal["标准", "紧凑"] = Field(
        default="标准",
        description=(
            "卡片尺寸：标准（900 宽）或紧凑（780 宽）。\n"
            "四种风格都不重排，紧凑时整张按比例缩小"
        ),
        json_schema_extra={"label": "卡片尺寸", "group": "外观", "order": 1},
    )

    @field_validator("size", mode="before")
    @classmethod
    def _size_compat(cls, value: object) -> str:
        return size_normalize(value)
    show_weather: bool = Field(
        default=True,
        description="健康手环右上角是否显示室外天气、湿度与风速（拿不到时显示「天气未更新」）",
        json_schema_extra={"label": "显示室外天气", "group": "外观", "order": 2},
    )


class LifeBodyConfig(PluginConfigBase):
    """麦麦身体插件配置。"""

    plugin: PluginSectionConfig = Field(default_factory=PluginSectionConfig)
    sim: SimConfig = Field(default_factory=SimConfig)
    sleep: SleepConfig = Field(default_factory=SleepConfig)
    cycle: CycleConfig = Field(default_factory=CycleConfig)
    exercise: ExerciseConfig = Field(default_factory=ExerciseConfig)
    speech: SpeechConfig = Field(default_factory=SpeechConfig)
    rescue: RescueConfig = Field(default_factory=RescueConfig)
    link: LinkConfig = Field(default_factory=LinkConfig)
    feeding: FeedingConfig = Field(default_factory=FeedingConfig)
    excretion: ExcretionConfig = Field(default_factory=ExcretionConfig)
    emotion: EmotionConfig = Field(default_factory=EmotionConfig)
    conflict: ConflictConfig = Field(default_factory=ConflictConfig)
    # v1.4.0 新增四段（血液/免疫/膳食营养/生活习惯），默认全开
    blood: BloodConfig = Field(default_factory=BloodConfig)
    immune: ImmuneConfig = Field(default_factory=ImmuneConfig)
    pharma: PharmaConfig = Field(default_factory=PharmaConfig)
    nutrition: NutritionConfig = Field(default_factory=NutritionConfig)
    habits: HabitsConfig = Field(default_factory=HabitsConfig)
    card: CardConfig = Field(default_factory=CardConfig)

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy(cls, data: object) -> object:
        """把 v1.5.0 之前的 UI 配置搬进 [card]，并抹掉已废弃的键。

        v1.5.0 曾把「界面风格」放在 [ui] style、让网页与卡片共用；1.5.0 修订后
        网页回到单一版式，风格只归卡片。老配置里的两处写法在这里就地兼容：

          [ui] style      → [card] style（[card] 自己已有值时以 [card] 为准）
          [card] theme    → 丢弃（每种风格自带配色，不再分红 / 白）

        只在内存里做，不改写磁盘上的 config.toml；真正落盘由
        plugin.normalize_plugin_config 负责。
        """

        if not isinstance(data, dict):
            return data
        data = dict(data)
        ui = data.pop("ui", None)
        raw_card = data.get("card")
        if raw_card is not None or isinstance(ui, dict):
            card = dict(raw_card) if isinstance(raw_card, dict) else {}
            card.pop("theme", None)
            if isinstance(ui, dict):
                style = ui.get("style")
                if style and not card.get("style"):
                    card["style"] = style
            data["card"] = card
        return data
