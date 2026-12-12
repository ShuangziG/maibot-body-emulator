# -*- coding: utf-8 -*-
"""三种新风格（poster / monitor / journal）共用的取值层。

把一次 BodyState 快照读成一份「已经算好、已经转成字符串」的字典，
交给各风格去排版。三条硬约束在这里统一兜住：

1. 只读 BodyState，绝不推进任何状态。
2. 任何字段缺失都要能降级 —— 全部走 getattr + 默认值，不抛 KeyError。
3. 不引任何外部资源：这里只产出纯文本与内联 SVG 片段。

分档阈值与状态词尽量沿用 translate.FEELING_LEVELS / NORMAL_BAND，
与既有 band 风格保持同一套口径，避免同一时刻两张卡片说法不一样。
"""

from __future__ import annotations

import html as _html

from .translate import FEELING_LEVELS, NORMAL_BAND, eat_phase

# 四种可选风格；非法值一律按 poster 处理（见 card.build_html）
STYLES = ("poster", "monitor", "journal", "band")

# 睡眠目标（小时）—— 与既有 band 风格同一口径
SLEEP_GOAL_H = 8.0

# 「最近一餐」最多显示多少字。超长会撑高卡片、让宿主视口不够高，
# 所以这里截断加省略号，而不是让文本无限换行。
MEAL_MAX = 40

_STAGE_ZH = {"awake": "清醒", "light": "浅睡", "deep": "深睡", "rem": "快速眼动"}
_PHASE_ZH = {"follicular": "卵泡期", "ovulation": "排卵期", "luteal": "黄体期"}
_UTERUS_ZH = {"menstrual": "行经期", "proliferative": "增殖期", "secretory": "分泌期"}

# 各体征的「标尺」量程（只是坐标轴范围，不是数据）。
# normal 取自 translate.NORMAL_BAND，缺项时用这里的兜底值。
_SCALE = {
    "hr": (40.0, 160.0, 55.0, 95.0),
    "map": (50.0, 140.0, 70.0, 105.0),
    "glucose": (2.5, 12.0, 3.9, 7.8),
    "rr": (6.0, 30.0, 10.0, 20.0),
    "sao2": (85.0, 100.0, 95.0, 100.0),
    "temp": (35.0, 40.0, 36.3, 37.3),
}


def esc(text) -> str:
    """HTML 转义；None / 空一律变空串。"""

    return _html.escape(str(text if text is not None else ""), quote=True)


def num(s, name: str, default: float = 0.0) -> float:
    """安全取一个浮点字段：属性不存在、None、非数字都回落 default。"""

    try:
        value = getattr(s, name, default)
        if value is None:
            return float(default)
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def txt(s, name: str, default: str = "") -> str:
    """安全取一个字符串字段。"""

    value = getattr(s, name, default)
    if value is None:
        return default
    text = str(value)
    return text if text else default


def clock(hour: float) -> tuple[str, str]:
    """把 0~24 的钟点相位变成 (时, 分)，两位补零。"""

    total = int(round((float(hour) % 24.0) * 60.0)) % 1440
    return f"{total // 60:02d}", f"{total % 60:02d}"


def ampm_of(hour: float) -> str:
    h = float(hour) % 24.0
    if 5.0 <= h < 12.0:
        return "上午"
    if 12.0 <= h < 18.0:
        return "下午"
    return "夜间"


def pick(table, value: float) -> str:
    """按 [(上界, 词), ...] 从低到高取档；越界回落最后一档。"""

    for hi, word in table:
        if value < hi:
            return word
    return table[-1][1]


def band_of(key: str) -> tuple[float, float, float, float]:
    """返回 (量程下界, 量程上界, 正常带下界, 正常带上界)。"""

    lo, hi, nlo, nhi = _SCALE.get(key, (0.0, 100.0, 0.0, 100.0))
    normal = NORMAL_BAND.get(key) if isinstance(NORMAL_BAND, dict) else None
    if isinstance(normal, (tuple, list)) and len(normal) == 2:
        try:
            nlo, nhi = float(normal[0]), float(normal[1])
        except (TypeError, ValueError):
            pass
    return lo, hi, nlo, nhi


def _clip(text: str, limit: int) -> str:
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _vitals(s) -> list[dict]:
    """六个体征：值、单位、状态词、tone，外加标尺量程。"""

    hr = num(s, "hr", 70.0)
    sbp = num(s, "sbp", 120.0)
    dbp = num(s, "dbp", 80.0)
    mapv = num(s, "map", (sbp + 2.0 * dbp) / 3.0)
    glucose = num(s, "glucose", 5.0)
    rr = num(s, "rr", 14.0)
    sao2 = num(s, "sao2", 98.0)
    temp = num(s, "temp", 36.8)

    hr_tone = ("warn" if hr < 60.0 else "ok" if hr < 85.0
               else "warn" if hr < 100.0 else "bad")
    map_tone = ("bad" if mapv < 60.0 else "warn" if mapv < 70.0 else "ok"
                if mapv < 100.0 else "warn" if mapv < 110.0 else "bad")
    sao2_tone = "bad" if sao2 < 94.0 else ("warn" if sao2 < 97.0 else "ok")
    glu_tone = ("bad" if (glucose < 3.0 or glucose > 9.0)
                else "warn" if (glucose < 4.0 or glucose > 6.5) else "ok")
    temp_tone = ("ok" if 36.3 <= temp <= 37.3
                 else "bad" if (temp < 35.5 or temp >= 38.0) else "warn")
    rr_tone = "ok" if 10.0 <= rr <= 20.0 else "warn"

    def _item(key, label, value, unit, word, tone, raw):
        lo, hi, nlo, nhi = band_of(key)
        return {
            "key": key, "label": label, "value": value, "unit": unit,
            "word": word, "tone": tone, "raw": raw,
            "scale_lo": lo, "scale_hi": hi, "norm_lo": nlo, "norm_hi": nhi,
        }

    return [
        _item("hr", "心率", f"{hr:.0f}", "bpm",
              pick(FEELING_LEVELS["hr"], hr), hr_tone, hr),
        _item("map", "血压", f"{sbp:.0f}/{dbp:.0f}", "mmHg",
              pick(FEELING_LEVELS["map"], mapv), map_tone, mapv),
        _item("glucose", "血糖", f"{glucose:.1f}", "mmol/L",
              pick(FEELING_LEVELS["glucose"], glucose), glu_tone, glucose),
        _item("rr", "呼吸", f"{rr:.0f}", "次/分",
              "平稳" if rr_tone == "ok" else "偏快或偏慢", rr_tone, rr),
        _item("sao2", "血氧", f"{sao2:.0f}", "%",
              pick(FEELING_LEVELS["sao2"], sao2), sao2_tone, sao2),
        _item("temp", "体温", f"{temp:.1f}", "℃",
              "正常" if temp_tone == "ok" else pick(FEELING_LEVELS["temp"], temp),
              temp_tone, temp),
    ]


def _feels(s) -> list[dict]:
    """四项体感（0~100）。"""

    energy = max(0.0, min(100.0, num(s, "energy", 80.0)))
    hunger = max(0.0, min(100.0, num(s, "hunger", 20.0)))
    thirst = max(0.0, min(100.0, num(s, "thirst", 20.0)))
    stress = max(0.0, min(100.0, num(s, "stress", 20.0)))
    return [
        {"key": "energy", "label": "精力", "value": energy,
         "tone": "ok" if energy >= 60.0 else ("warn" if energy >= 30.0 else "bad")},
        {"key": "hunger", "label": "饥饿", "value": hunger,
         "tone": "ok" if hunger < 45.0 else ("warn" if hunger < 70.0 else "bad")},
        {"key": "thirst", "label": "口渴", "value": thirst,
         "tone": "ok" if thirst < 50.0 else ("warn" if thirst < 75.0 else "bad")},
        {"key": "stress", "label": "压力", "value": stress,
         "tone": "ok" if stress < 40.0 else ("warn" if stress < 70.0 else "bad")},
    ]


def _weather(s, show_weather: bool) -> dict | None:
    """天气；有值且更新过才返回，否则 None（各风格自行渲染「未更新」）。"""

    if not show_weather:
        return None
    temp = getattr(s, "env_temp_c", None)
    updated = num(s, "env_updated_at", 0.0)
    if temp is None or updated <= 0.0:
        return None
    try:
        temp_v = float(temp)
    except (TypeError, ValueError):
        return None
    feels = getattr(s, "env_feels_c", None)
    try:
        feels_v = float(feels) if feels is not None else None
    except (TypeError, ValueError):
        feels_v = None
    humidity = num(s, "env_humidity", 0.0)
    wind = num(s, "env_wind_ms", 0.0)
    return {
        "temp": temp_v,
        "temp_text": f"{temp_v:.0f}",
        "feels_text": f"{feels_v:.0f}" if feels_v is not None else "—",
        "indoor": bool(getattr(s, "env_indoor", True)),
        "where": "室内" if bool(getattr(s, "env_indoor", True)) else "室外",
        "humidity": humidity,
        "wind": wind,
    }


def _sleep(s) -> dict:
    last_night = max(0.0, num(s, "last_sleep_hours", 0.0))
    stage = txt(s, "sleep_stage", "awake") or "awake"
    sleeping = bool(getattr(s, "sleeping", False))
    light = max(0.0, num(s, "dur_light", 0.0)) / 3600.0
    deep = max(0.0, num(s, "dur_deep", 0.0)) / 3600.0
    rem = max(0.0, num(s, "dur_rem", 0.0)) / 3600.0
    has_struct = (light + deep + rem) > 0.0
    quality = num(s, "sleep_quality", 0.0)
    wakes = int(num(s, "wake_count", 0.0))
    stage_text = _STAGE_ZH.get(stage, stage) if sleeping else "清醒中"
    return {
        "hours": last_night,
        "hours_text": f"{last_night:.1f}",
        "goal": SLEEP_GOAL_H,
        "ratio": min(1.0, last_night / SLEEP_GOAL_H) if SLEEP_GOAL_H > 0 else 0.0,
        "stage_text": stage_text,
        "sleeping": sleeping,
        "has_struct": has_struct,
        "light": light, "deep": deep, "rem": rem,
        "light_text": f"{light:.1f}", "deep_text": f"{deep:.1f}", "rem_text": f"{rem:.1f}",
        "quality": quality, "quality_text": f"{quality:.0f}",
        "wakes": wakes, "wakes_text": str(wakes),
    }


def _cycle(s) -> dict:
    day = max(0.0, num(s, "menstrual_day", 0.0))
    length = num(s, "cycle_length", 28.0)
    if length <= 0.0:
        length = 28.0
    phase = txt(s, "menstrual_phase", "")
    uterus = txt(s, "uterus_phase", "")
    phase_name = _PHASE_ZH.get(phase, "-")
    return {
        "day": day,
        "day_text": f"{day:.0f}",
        "length": length,
        "length_text": f"{length:.0f}",
        "phase_name": phase_name,
        "uterus_name": _UTERUS_ZH.get(uterus, "-"),
        "estrogen_text": f"{num(s, 'estrogen', 0.0):.2f}",
        "progesterone_text": f"{num(s, 'progesterone', 0.0):.2f}",
        "pain_text": f"{num(s, 'pain', 0.0):.0f}",
    }


def snapshot(s, *, cycle_enabled: bool = False, day_no: float = 1.0,
             date_text: str = "", weekday_text: str = "",
             show_weather: bool = True) -> dict:
    """把一次快照读成三种新风格共用的数据字典。

    只读 s，不写 s；缺字段全部回落默认值。
    """

    hour = num(s, "hour", 0.0)
    hh, mm = clock(hour)

    health = max(0.0, min(100.0, num(s, "health", 100.0)))
    health_tone = "ok" if health >= 80.0 else ("warn" if health >= 40.0 else "bad")
    health_word = ("状态良好" if health_tone == "ok"
                   else "有点吃力" if health_tone == "warn" else "需要休息")

    debt = max(0.0, num(s, "sleep_debt", 0.0))
    debt_tone = "ok" if debt < 1.0 else ("warn" if debt < 3.0 else "bad")
    debt_word = ("基本没有" if debt_tone == "ok"
                 else "略有累积" if debt_tone == "warn" else "累积偏高")

    immune_tone_v = num(s, "immune_tone", 1.0)
    sickness = num(s, "sickness", 0.0)
    if sickness >= 0.25 or immune_tone_v < 0.7:
        immune_word, immune_tone, immune_desc = "虚弱", "bad", "抵抗力低"
    elif immune_tone_v < 0.9 or sickness >= 0.1:
        immune_word, immune_tone, immune_desc = "偏弱", "warn", "略有下降"
    else:
        immune_word, immune_tone, immune_desc = "良好", "ok", "抵抗力正常"

    pain = max(0.0, min(100.0, num(s, "pain", 0.0)))
    pain_tone = "ok" if pain < 20.0 else ("warn" if pain < 50.0 else "bad")
    pain_word = ("基本无痛" if pain_tone == "ok"
                 else "轻微不适" if pain_tone == "warn" else "明显疼痛")

    gastric = max(0.0, num(s, "gastric_volume", 0.0))
    gut_note = eat_phase(gastric) if gastric > 60.0 else "空腹"
    meal = _clip(txt(s, "last_meal_items", "") or "还没有记录", MEAL_MAX)

    now_t = num(s, "t", 0.0)
    hospital_until = num(s, "hospital_until", 0.0)
    flag = ""
    if hospital_until > now_t:
        flag = f"正在医院接受急救，还有约 {(hospital_until - now_t) / 3600.0:.1f} 小时"
    elif bool(getattr(s, "critical", False)):
        flag = "生命体征不稳，正在观察"

    date_bits = [b for b in (str(date_text or ""), str(weekday_text or "")) if b]
    date_line = " · ".join(date_bits) if date_bits else "—"

    return {
        "hh": hh, "mm": mm, "clock_text": f"{hh}:{mm}",
        "ampm": ampm_of(hour),
        "hour": hour,
        "day_no": float(day_no or 1.0),
        "day_no_text": f"第 {float(day_no or 1.0):.1f} 天",
        "date_text": str(date_text or ""),
        "weekday_text": str(weekday_text or ""),
        "date_line": date_line,
        "weather": _weather(s, show_weather),
        "vitals": _vitals(s),
        "feels": _feels(s),
        "health": health, "health_text": f"{health:.0f}",
        "health_tone": health_tone, "health_word": health_word,
        "debt": debt, "debt_text": f"{debt:.1f}",
        "debt_tone": debt_tone, "debt_word": debt_word,
        "immune_word": immune_word, "immune_tone": immune_tone,
        "immune_desc": immune_desc,
        "pain": pain, "pain_text": f"{pain:.0f}",
        "pain_tone": pain_tone, "pain_word": pain_word,
        "gastric": gastric, "gastric_text": f"{gastric:.0f}",
        "gut_note": gut_note, "meal": meal,
        "sleep": _sleep(s),
        "cycle": _cycle(s) if cycle_enabled else None,
        "cycle_enabled": bool(cycle_enabled),
        "flag": flag,
    }
