# -*- coding: utf-8 -*-
"""把一次身体快照画成一张 HTML 卡片，供 render.html2png 出图。

设计约束（由宿主决定，不是偏好）：
1. 宿主 render.html2png 默认 allow_network=False，外部字体、CSS、图片一律加载不到，
   所以样式必须全写在文档内联的 <style> 里，颜色不能引用外部变量。
2. 卡片是给人看快照，不承载仿真 —— 只读 BodyState，不推进任何状态。
3. 任何字段缺失都要能降级，不能用 KeyError 把整张图搞没。

2026-11-29：从「竖排信息流」改成参考手环 App 的仪表盘版式 ——
左上是 6 个体征格子（图标 + 大数字 + 状态词），右侧是大钟 / 天气 / 日期，
下面依次是体感条、消化与睡眠、健康分，月经周期启用时再追加一段。

2026-12-12：新增三种可选风格（poster / monitor / journal），
2026-12-13 修订：风格改由配置 [card] style 决定（[ui] 段已删除），
本文件里的原版式保留为 band；四种风格各有固定配色，只剩 band 仍吃 theme 参数
（默认 dark），compact 时整张卡片用 CSS zoom 缩小。
"""

from __future__ import annotations

import html as _html
from string import Template

from .translate import FEELING_LEVELS, eat_phase
from .card_common import STYLES

# 两种尺寸：宽、高（px，CSS 像素；实际出图由 device_scale_factor 放大）
SIZES = {
    "large": (900, 1200),
    "compact": (780, 980),
}

THEMES = ("dark", "light")

# 可选风格（单一来源在 card_common.STYLES）。非法值一律按 poster。

# 三种新风格的卡片宽度：large 固定 900，compact 靠 CSS zoom 缩到 780。
_NEW_WIDTH = {"large": 900, "compact": 780}

# 三种新风格的卡片高度上限（CSS 像素，按 large 量；compact 按 780/900 折算）。
# 数值来自 temp/probes/measure-card.py 的实测：最坏情况（住院横幅 + 超长一餐 +
# 周期启用）实测 poster 1658 / monitor 1298 / journal 1242，这里再留约 8% 余量。
# 宿主用 (宽+40, 高+40) 设视口，视口比卡片矮会被裁，所以宁可多留。
_NEW_HEIGHT = {
    "poster": {"large": 1800, "compact": 1570},
    "monitor": {"large": 1420, "compact": 1240},
    "journal": {"large": 1360, "compact": 1190},
}


_PALETTE = {
    "dark": {
        "bg": "#0b0f16",
        "card": "linear-gradient(165deg,#141b26 0%,#101620 100%)",
        "border": "#253040",
        "fg": "#e8eef7",
        "muted": "#8ea0b8",
        "panel": "#151d29",
        "panel_border": "#243043",
        "track": "#22303f",
        "ok": "#4ade80",
        "warn": "#fbbf24",
        "bad": "#f87171",
        "info": "#60a5fa",
        "accent": "#7dd3fc",
        "clock": "#ffffff",
        "glow": "rgba(125,211,252,.10)",
    },
    "light": {
        "bg": "#eef2f7",
        "card": "linear-gradient(165deg,#ffffff 0%,#f4f7fb 100%)",
        "border": "#d6deea",
        "fg": "#111827",
        "muted": "#5b6b82",
        "panel": "#f7f9fc",
        "panel_border": "#e1e8f2",
        "track": "#e3e9f2",
        "ok": "#16a34a",
        "warn": "#d97706",
        "bad": "#dc2626",
        "info": "#2563eb",
        "accent": "#0284c7",
        "clock": "#0f172a",
        "glow": "rgba(2,132,199,.06)",
    },
}

# 内联 SVG 图标：不依赖字体，任何渲染环境都能出图
_ICONS = {
    "heart": '<path d="M12 20s-7-4.4-7-9.6A4.4 4.4 0 0 1 12 7.2a4.4 4.4 0 0 1 7 3.2C19 15.6 12 20 12 20z"/>',
    "pressure": '<circle cx="12" cy="12" r="8"/><path d="M12 12l4.2-3.2"/><circle cx="12" cy="12" r="1.4"/>',
    "glucose": '<path d="M12 3.2s6 6.6 6 10a6 6 0 0 1-12 0c0-3.4 6-10 6-10z"/>',
    "breath": ('<path d="M12 4v7.2"/><path d="M9.2 11.2c0 3.2-2 3.2-3 5.2s0 4 2 4 3.2-2 3.2-5.2"/>'
               '<path d="M14.8 11.2c0 3.2 2 3.2 3 5.2s0 4-2 4-3.2-2-3.2-5.2"/>'),
    "sao2": '<path d="M12 3.2s6 6.6 6 10a6 6 0 0 1-12 0c0-3.4 6-10 6-10z"/><circle cx="12" cy="14" r="2"/>',
    "temp": '<path d="M10 4.2a2 2 0 0 1 4 0v8.6a4 4 0 1 1-4 0z"/><circle cx="12" cy="17" r="2.4"/>',
}


def _esc(text) -> str:
    return _html.escape(str(text or ""), quote=True)


def _clock(hour: float) -> tuple[str, str]:
    total = int(round((hour % 24.0) * 60))
    return f"{total // 60:02d}", f"{total % 60:02d}"


def _pick(table, value: float) -> str:
    for hi, word in table:
        if value < hi:
            return word
    return table[-1][1]


def _tone(levels, value: float) -> str:
    for hi, _word, tone in levels:
        if value < hi:
            return tone
    return levels[-1][2]


def _svg(name: str, color: str) -> str:
    body = _ICONS.get(name, "")
    return (
        f'<svg viewBox="0 0 24 24" width="22" height="22" fill="none" '
        f'stroke="{color}" stroke-width="1.6" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{body}</svg>'
    )


def _tile(label: str, value: str, unit: str, word: str, tone: str, icon: str) -> str:
    return (
        f'<div class="tile">'
        f'<div class="tile-ic t-{tone}">{_svg(icon, "currentColor")}</div>'
        f'<div class="tile-body">'
        f'<div class="tile-label">{_esc(label)}</div>'
        f'<div class="tile-value">{_esc(value)}<span class="tile-unit">{_esc(unit)}</span></div>'
        f'<div class="tile-word t-{tone}">{_esc(word)}</div>'
        f'</div></div>'
    )


def _bar(label: str, value: float, maximum: float, tone: str) -> str:
    ratio = 0.0 if maximum <= 0 else max(0.0, min(1.0, float(value) / maximum))
    return (
        f'<div class="bar-row">'
        f'<span class="bar-label">{_esc(label)}</span>'
        f'<span class="bar-track"><span class="bar-fill t-{tone}" '
        f'style="width:{ratio * 100:.1f}%"></span></span>'
        f'<span class="bar-value">{float(value):.0f}</span>'
        f'</div>'
    )


_RING_R = 52.0
_RING_C = 2.0 * 3.141592653589793 * _RING_R


def _ring_svg(progress: float, color: str, center_top: str, center_bottom: str = "",
              size: int = 104, track: str = "rgba(148,163,184,.25)",
              num_size: int = 32) -> str:
    """单色进度环。progress 0~1，超出截断；中心放一到两行字。"""

    p = max(0.0, min(1.0, float(progress)))
    dash = _RING_C * p
    _main_y = 60.0 + num_size * 0.35 - (6.0 if center_bottom else 0.0)
    _sub_y = _main_y + 15.0
    return (
        f'<svg class="ring" viewBox="0 0 120 120" width="{size}" height="{size}" aria-hidden="true">'
        f'<circle cx="60" cy="60" r="{_RING_R}" fill="none" stroke="{track}" stroke-width="12"/>'
        f'<circle cx="60" cy="60" r="{_RING_R}" fill="none" stroke="{color}" stroke-width="12" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.2f} {_RING_C:.2f}" '
        f'transform="rotate(-90 60 60)"/>'
        f'<text x="60" y="{_main_y:.1f}" text-anchor="middle" '
        f'font-size="{num_size}" font-weight="700" fill="{color}">{_esc(center_top)}</text>'
        + (f'<text x="60" y="{_sub_y:.1f}" text-anchor="middle" font-size="12" fill="currentColor" '
           f'opacity=".7">{_esc(center_bottom)}</text>' if center_bottom else "")
        + '</svg>'
    )


def _cycle_ring(day: float, length: float, segments, center_top: str,
                center_bottom: str = "", size: int = 104,
                dot_fill: str = "#0b0f16") -> str:
    """周期环：四段相位各一色，当前进度处一个圆点。

    segments: [(起点天, 终点天, 颜色), ...]；day 为周期内第几天（0..length）。
    """
    L = max(1.0, float(length or 28.0))
    d = max(0.0, min(L, float(day or 0.0)))
    arcs = []
    for start, end, color in segments:
        a0 = max(0.0, float(start))
        b0 = min(L, float(end))
        if b0 <= a0:
            continue
        # 已完成部分：相位本色、实心
        a_done = min(a0, d)
        b_done = min(b0, d)
        if b_done > a_done:
            frac = (b_done - a_done) / L
            dash = _RING_C * frac
            offset = -_RING_C * (a_done / L)
            arcs.append(
                f'<circle cx="60" cy="60" r="{_RING_R}" fill="none" stroke="{color}" stroke-width="12" '
                f'stroke-dasharray="{dash:.2f} {_RING_C - dash:.2f}" '
                f'stroke-dashoffset="{offset:.2f}" transform="rotate(-90 60 60)"/>'
            )
        # 尚未走到部分：同色淡显，作为进度轨道
        a_todo = max(a0, d)
        b_todo = b0
        if b_todo > a_todo:
            frac = (b_todo - a_todo) / L
            dash = _RING_C * frac
            offset = -_RING_C * (a_todo / L)
            arcs.append(
                f'<circle cx="60" cy="60" r="{_RING_R}" fill="none" stroke="{color}" stroke-width="12" '
                f'stroke-dasharray="{dash:.2f} {_RING_C - dash:.2f}" '
                f'stroke-dashoffset="{offset:.2f}" transform="rotate(-90 60 60)" opacity=".18"/>'
            )
    # 当前相位色用于中心文字
    active_color = "#e2e8f0"
    for start, end, color in segments:
        if float(start) <= d <= float(end):
            active_color = color
            break
    # 圆点标记
    import math as _m
    ang = (d / L) * 2.0 * _m.pi - _m.pi / 2.0
    dotx = 60 + _RING_R * _m.cos(ang)
    doty = 60 + _RING_R * _m.sin(ang)
    return (
        f'<svg class="ring" viewBox="0 0 120 120" width="{size}" height="{size}" aria-hidden="true">'
        + "".join(arcs)
        + f'<circle cx="{dotx:.1f}" cy="{doty:.1f}" r="4.2" fill="{dot_fill}" stroke="{active_color}" stroke-width="2.5"/>'
        + f'<text x="60" y="{50 if center_bottom else 64}" text-anchor="middle" '
          f'font-size="21" font-weight="700" fill="{active_color}">{_esc(center_top)}</text>'
        + (f'<text x="60" y="72" text-anchor="middle" font-size="11" fill="currentColor" '
           f'opacity=".7">{_esc(center_bottom)}</text>' if center_bottom else "")
        + '</svg>'
    )


def _panel(title: str, inner: str, extra_cls: str = "") -> str:
    return (
        f'<section class="panel {extra_cls}">'
        f'<div class="panel-title">{_esc(title)}</div>{inner}</section>'
    )


def _build_band_html(s, cycle_enabled: bool = False, theme: str = "dark",
                     size: str = "large", day_no: float = 1.0,
                     date_text: str = "", weekday_text: str = "",
                     show_weather: bool = True) -> str:
    """【band 风格】把 BodyState 画成一张 PNG 卡片对应的 HTML。

    这是 2026-11-29 起一直在用的原版式，style=band 时原样输出，不做任何改写。

    theme: dark / light（其它值按 dark）
    size: large / compact（其它值按 large）
    cycle_enabled: False 时不输出月经区块 —— 该功能默认关闭，界面上不该出现。
    """

    theme = theme if theme in THEMES else "dark"
    size = size if size in SIZES else "large"
    width, height = SIZES[size]
    p = _PALETTE[theme]
    ring_size = 104 if size == "large" else 86

    hr_tone = _tone([(50, "", "warn"), (60, "", "warn"), (85, "", "ok"),
                     (100, "", "warn"), (999, "", "bad")], s.hr)
    map_tone = _tone([(60, "", "bad"), (70, "", "warn"), (100, "", "ok"),
                      (110, "", "warn"), (999, "", "bad")], s.map)
    sao2_tone = "bad" if s.sao2 < 94 else ("warn" if s.sao2 < 97 else "ok")
    glu_tone = "bad" if (s.glucose < 3.0 or s.glucose > 9.0) else (
        "warn" if (s.glucose < 4.0 or s.glucose > 6.5) else "ok")
    temp_tone = "ok" if 36.3 <= s.temp <= 37.3 else (
        "bad" if (s.temp < 35.5 or s.temp >= 38.0) else "warn")
    rr_tone = "ok" if 10.0 <= s.rr <= 20.0 else "warn"
    health_tone = "ok" if s.health >= 80 else ("warn" if s.health >= 40 else "bad")
    _debt = float(getattr(s, "sleep_debt", 0.0) or 0.0)
    debt_tone = "ok" if _debt < 1.0 else ("warn" if _debt < 3.0 else "bad")
    _pain = float(getattr(s, "pain", 0.0) or 0.0)
    pain_tone = "ok" if _pain < 20.0 else ("warn" if _pain < 50.0 else "bad")
    _tone_v = float(getattr(s, "immune_tone", 1.0) or 1.0)
    _sick = float(getattr(s, "sickness", 0.0) or 0.0)
    if _sick >= 0.25 or _tone_v < 0.7:
        _immune_word, immune_tone_cls = "虚弱", "bad"
    elif _tone_v < 0.9 or _sick >= 0.1:
        _immune_word, immune_tone_cls = "偏弱", "warn"
    else:
        _immune_word, immune_tone_cls = "良好", "ok"
    pressure_tone = "ok" if s.stress < 40 else ("warn" if s.stress < 70 else "bad")
    energy_tone = "ok" if s.energy >= 60 else ("warn" if s.energy >= 30 else "bad")
    hunger_tone = "ok" if s.hunger < 45 else ("warn" if s.hunger < 70 else "bad")
    thirst_tone = "ok" if s.thirst < 50 else ("warn" if s.thirst < 75 else "bad")

    tiles = "".join([
        _tile("心率", f"{s.hr:.0f}", "bpm", _pick(FEELING_LEVELS["hr"], s.hr), hr_tone, "heart"),
        _tile("血压", f"{s.sbp:.0f}/{s.dbp:.0f}", "mmHg",
              _pick(FEELING_LEVELS["map"], s.map), map_tone, "pressure"),
        _tile("血糖", f"{s.glucose:.1f}", "mmol/L",
              _pick(FEELING_LEVELS["glucose"], s.glucose), glu_tone, "glucose"),
        _tile("呼吸", f"{s.rr:.0f}", "次/分",
              "平稳" if rr_tone == "ok" else "偏快或偏慢", rr_tone, "breath"),
        _tile("血氧", f"{s.sao2:.0f}", "%",
              _pick(FEELING_LEVELS["sao2"], s.sao2), sao2_tone, "sao2"),
        _tile("体温", f"{s.temp:.1f}", "℃",
              ("正常" if temp_tone == "ok"
               else _pick(FEELING_LEVELS["temp"], s.temp)), temp_tone, "temp"),
    ])

    bars = "".join([
        _bar("精力", s.energy, 100.0, energy_tone),
        _bar("饥饿", s.hunger, 100.0, hunger_tone),
        _bar("口渴", s.thirst, 100.0, thirst_tone),
        _bar("压力", s.stress, 100.0, pressure_tone),
    ])

    # ---- 大钟 / 天气 / 日期 ----
    hh, mm = _clock(float(getattr(s, "hour", 0.0) or 0.0))
    _hour = float(getattr(s, "hour", 0.0) or 0.0)
    ampm = "上午" if 5 <= _hour < 12 else ("下午" if 12 <= _hour < 18 else "夜间")

    weather = getattr(s, "env_temp_c", None)
    indoor = bool(getattr(s, "env_indoor", True))
    feels = getattr(s, "env_feels_c", None)
    updated = float(getattr(s, "env_updated_at", 0.0) or 0.0)
    weather_inner = '<div class="wx-empty">天气未更新</div>'
    if show_weather and weather is not None and updated > 0.0:
        try:
            wt = float(weather)
            fi = f'{float(feels):.0f}' if feels is not None else "—"
            where = "室内" if indoor else "室外"
            _hum = float(getattr(s, "env_humidity", 0.0) or 0.0)
            _wind = float(getattr(s, "env_wind_ms", 0.0) or 0.0)
            _extra = []
            if _hum > 0.0:
                _extra.append(f"湿度 {_hum:.0f}%")
            if _wind > 0.0:
                _extra.append(f"风速 {_wind:.1f} m/s")
            weather_inner = (
                f'<div class="wx-row"><span class="wx-temp">{wt:.0f}<i>℃</i></span>'
                f'<span class="wx-sun">☀</span></div>'
                f'<div class="wx-meta">{where} · 体感 {fi}℃</div>'
                + (f'<div class="wx-meta">{" · ".join(_extra)}</div>' if _extra else "")
            )
        except (TypeError, ValueError):
            pass

    day_text = f"第 {float(day_no):.1f} 天 · {hh}:{mm}"
    date_bits = [b for b in (date_text, weekday_text) if b]
    date_line = " · ".join(date_bits) if date_bits else "—"

    # ---- 消化 / 睡眠 ----
    gastric = float(getattr(s, "gastric_volume", 0.0) or 0.0)
    gut_note = eat_phase(gastric) if gastric > 60.0 else "空腹"
    meal = getattr(s, "last_meal_items", "") or "还没有记录"
    gut_inner = (
        f'<div class="kv"><span>胃内容物</span><b>{gastric:.0f} mL · {_esc(gut_note)}</b></div>'
        f'<div class="kv"><span>最近一餐</span><b class="wrap">{_esc(meal)}</b></div>'
    )

    _last_night = float(getattr(s, "last_sleep_hours", 0.0) or 0.0)
    _sleep_goal = 8.0
    _sleep_p = min(1.0, _last_night / _sleep_goal) if _sleep_goal > 0 else 0.0
    sleep_ring = _ring_svg(_sleep_p, "#a78bfa", f"{_last_night:.1f}h", "目标 8h",
                           size=ring_size, track=p["track"])
    _stage_zh = {"awake": "清醒", "light": "浅睡", "deep": "深睡", "rem": "快速眼动"}
    _stage = str(getattr(s, "sleep_stage", "awake") or "awake")
    _sleeping = bool(getattr(s, "sleeping", False))
    _lh = float(getattr(s, "dur_light", 0.0) or 0.0) / 3600.0
    _dh = float(getattr(s, "dur_deep", 0.0) or 0.0) / 3600.0
    _rh = float(getattr(s, "dur_rem", 0.0) or 0.0) / 3600.0
    if _lh + _dh + _rh > 0.0:
        sleep_inner = (
            f'<div class="panel-row">{sleep_ring}<div class="kv-col">'
            f'<div class="kv"><span>当前阶段</span><b>{_esc(_stage_zh.get(_stage, _stage)) if _sleeping else "清醒中"}</b></div>'
            f'<div class="kv"><span>浅睡 / 深睡 / REM</span><b>{_lh:.1f}h / {_dh:.1f}h / {_rh:.1f}h</b></div>'
            f'<div class="kv"><span>质量 · 夜醒</span>'
            f'<b>{float(getattr(s, "sleep_quality", 0.0) or 0.0):.0f} 分 · '
            f'{int(getattr(s, "wake_count", 0) or 0)} 次</b></div>'
            '</div></div>'
        )
    else:
        sleep_inner = (
            f'<div class="panel-row">{sleep_ring}<div class="kv-col">'
            '<div class="kv"><span>当前阶段</span><b>清醒中</b></div>'
            '<div class="kv"><span>睡眠结构</span><b>将在第一次睡眠后记录</b></div>'
            '</div></div>'
        )

    # ---- 月经（仅启用时）----
    cycle_block = ""
    if cycle_enabled:
        _ph = {"follicular": "卵泡期", "ovulation": "排卵期", "luteal": "黄体期"}
        _ut = {"menstrual": "行经期", "proliferative": "增殖期", "secretory": "分泌期"}
        _phase = str(getattr(s, "menstrual_phase", "") or "")
        _uterus = str(getattr(s, "uterus_phase", "") or "")
        _day = float(getattr(s, "menstrual_day", 0.0) or 0.0)
        _len = float(getattr(s, "cycle_length", 28.0) or 28.0)
        _ovu = _len * 0.5
        _segs = [
            (0.0, 5.0, "#f472b6"),                 # 行经
            (5.0, _ovu - 1.0, "#34d399"),          # 卵泡
            (_ovu - 1.0, _ovu + 1.0, "#fbbf24"),   # 排卵
            (_ovu + 1.0, _len, "#a78bfa"),         # 黄体
        ]
        _phase_name = _ph.get(_phase, "-")
        cycle_ring = _cycle_ring(_day, _len, _segs, f"第 {_day:.0f} 天", _phase_name,
                                 size=ring_size, dot_fill=p["panel"])
        cycle_block = _panel(
            "月经周期",
            f'<div class="panel-row">{cycle_ring}<div class="kv-col">'
            f'<div class="kv"><span>相位</span><b>{_esc(_phase_name)} · {_esc(_ut.get(_uterus, "-"))}</b></div>'
            f'<div class="kv"><span>周期长度</span><b>{_len:.0f} 天</b></div>'
            f'<div class="kv"><span>雌激素 / 孕激素</span>'
            f'<b>{float(getattr(s, "estrogen", 0.0) or 0.0):.2f} / '
            f'{float(getattr(s, "progesterone", 0.0) or 0.0):.2f}</b></div>'
            f'<div class="kv"><span>疼痛</span>'
            f'<b>{float(getattr(s, "pain", 0.0) or 0.0):.0f} / 100</b></div>'
            '</div></div>',
            "panel-cycle",
        )

    flag = ""
    if float(getattr(s, "hospital_until", 0.0) or 0.0) > s.t:
        left_h = (float(s.hospital_until) - s.t) / 3600.0
        flag = f'<div class="flag">正在医院接受急救，还有约 {left_h:.1f} 小时</div>'
    elif bool(getattr(s, "critical", False)):
        flag = '<div class="flag">生命体征不稳，正在观察</div>'

    css = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { margin: 0; padding: 20px; background: $bg;
         font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
         -webkit-font-smoothing: antialiased; }
  #card { width: ${w}px; background: $card;
          border: 1px solid $border; border-radius: 22px;
          padding: 26px 26px 20px; color: $fg; position: relative; }
  .head { display: flex; align-items: flex-end; justify-content: space-between;
          padding-bottom: 18px; border-bottom: 1px solid $border; }
  .brand h1 { font-size: 26px; font-weight: 800; letter-spacing: .5px; display: inline; }
  .brand .sub { font-size: 14px; color: $muted; margin-left: 10px; }
  .meta { text-align: right; }
  .meta .day { display: block; font-size: 15px; color: $muted; }
  .meta .ampm { display: block; font-size: 13px; color: $muted; margin-top: 4px; }
  .grid-top { display: grid; grid-template-columns: 1.62fr 1fr; gap: 16px; margin-top: 18px; }
  .vitals { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .tile { display: flex; align-items: center; gap: 12px; padding: 14px 14px;
          background: $panel; border: 1px solid $panel_border; border-radius: 16px; }
  .tile-ic { width: 42px; height: 42px; border-radius: 12px; flex: 0 0 42px;
             display: flex; align-items: center; justify-content: center;
             background: $glow; }
  .tile-body { min-width: 0; }
  .tile-label { font-size: 13px; color: $muted; margin-bottom: 4px; }
  .tile-value { font-size: 27px; font-weight: 700; line-height: 1.05; letter-spacing: .5px; }
  .tile-unit { font-size: 12px; font-weight: 400; color: $muted; margin-left: 4px; }
  .tile-word { font-size: 12px; margin-top: 5px; }
  .side { display: flex; flex-direction: column; justify-content: space-between; gap: 12px;
          background: $panel; border: 1px solid $panel_border;
          border-radius: 18px; padding: 16px 18px; }
  .clock { text-align: center; color: $clock; font-size: 88px; font-weight: 800;
           line-height: .95; letter-spacing: -1px; font-variant-numeric: tabular-nums; }
  .wx-row { display: flex; align-items: center; justify-content: flex-end; gap: 10px; }
  .wx-temp { font-size: 30px; font-weight: 700; }
  .wx-temp i { font-size: 14px; font-style: normal; color: $muted; margin-left: 2px; }
  .wx-sun { font-size: 26px; }
  .wx-meta { font-size: 12px; color: $muted; margin-top: 4px; text-align: right; }
  .wx-empty { font-size: 13px; color: $muted; text-align: center; padding: 8px 0; }
  .date { font-size: 13px; color: $muted; text-align: right;
          border-top: 1px dashed $border; padding-top: 10px; }
  .grid-mid { display: grid; grid-template-columns: 1.62fr 1fr; gap: 16px; margin-top: 16px; }
  .panel { background: $panel; border: 1px solid $panel_border;
           border-radius: 18px; padding: 16px 18px; }
  .panel-title { font-size: 13px; color: $muted; margin-bottom: 12px; letter-spacing: .5px; }
  .bar-row { display: grid; grid-template-columns: 46px 1fr 42px; align-items: center;
             gap: 10px; margin-bottom: 12px; font-size: 13px; }
  .bar-row:last-child { margin-bottom: 0; }
  .bar-label { color: $muted; }
  .bar-track { height: 8px; background: $track; border-radius: 999px; overflow: hidden; }
  .bar-fill { display: block; height: 100%; border-radius: 999px; }
  .bar-value { text-align: right; font-size: 14px; }
  .health { display: flex; flex-direction: column; justify-content: center;
            align-items: flex-start; }
  .panel-row { display: flex; align-items: center; gap: 16px; }
  .kv-col { flex: 1; min-width: 0; }
  .ring-wrap { display: flex; justify-content: center; padding: 2px 0 6px; }
  .health-row { display: flex; align-items: center; justify-content: flex-start; gap: 14px;
                padding-left: 2px; }
  .mini { min-width: 118px; }
  .mini-row { display: flex; align-items: baseline; justify-content: space-between;
              gap: 10px; font-size: 12px; padding: 4px 0;
              border-bottom: 1px dashed $border; }
  .mini-row:last-child { border-bottom: 0; }
  .mini-row span { color: $muted; }
  .mini-row b { font-weight: 600; font-size: 14px; }
  .size-compact .mini { min-width: 96px; }
  .size-compact .mini-row b { font-size: 12px; }
  .panel-row svg.ring { flex: 0 0 auto; }
  .size-compact .panel-row { gap: 10px; }
  .health .hnum { font-size: 56px; font-weight: 800; line-height: 1; }
  .health .hnum i { font-size: 18px; font-style: normal; color: $muted; margin-left: 4px; }
  .health .hint { font-size: 12px; color: $muted; margin-top: 8px; text-align: left; }
  .grid-bot { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 16px; }
  .kv { display: flex; justify-content: space-between; gap: 12px; font-size: 13px;
        padding: 6px 0; border-bottom: 1px dashed $border; }
  .kv:last-child { border-bottom: 0; padding-bottom: 0; }
  .kv span { color: $muted; white-space: nowrap; }
  .kv b { font-weight: 600; text-align: right; }
  .kv b.wrap { white-space: normal; }
  .panel-cycle { margin-top: 16px; }
  .flag { margin-top: 14px; padding: 10px 14px; border-radius: 12px; font-size: 13px;
          background: rgba(248,113,113,.12); border: 1px solid rgba(248,113,113,.4);
          color: $bad; }
  .foot { margin-top: 16px; padding-top: 12px; border-top: 1px solid $border;
          display: flex; justify-content: space-between; font-size: 11px; color: $muted; }
  .t-ok { color: $ok; } .t-warn { color: $warn; } .t-bad { color: $bad; }
  .t-info { color: $info; }
  .t-ok .bar-fill, .bar-fill.t-ok { background: $ok; }
  .bar-fill.t-warn { background: $warn; }
  .bar-fill.t-bad { background: $bad; }
  .bar-fill.t-info { background: $info; }
  .size-compact #card { padding: 18px 18px 14px; }
  .size-compact .brand h1 { font-size: 24px; }
  .size-compact .clock .hh { font-size: 68px; }
  .size-compact .clock .mm { font-size: 40px; }
  .size-compact .tile-value { font-size: 22px; }
  .size-compact .tile { padding: 10px 11px; gap: 9px; }
  .size-compact .tile-ic { width: 34px; height: 34px; flex: 0 0 34px; }
  .size-compact .health .hnum { font-size: 44px; }
  .size-compact .grid-top, .size-compact .grid-mid, .size-compact .grid-bot { gap: 11px; }
"""
    css = Template(css).substitute({
        "bg": p["bg"], "card": p["card"], "border": p["border"], "fg": p["fg"],
        "muted": p["muted"], "panel": p["panel"], "panel_border": p["panel_border"],
        "track": p["track"], "ok": p["ok"], "warn": p["warn"], "bad": p["bad"],
        "info": p["info"], "accent": p["accent"], "clock": p["clock"],
        "glow": p["glow"], "w": width, "h": height,
    })

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head>
<body class="theme-{theme} size-{size}">
<div id="card" class="theme-{theme} size-{size}">
  <header class="head">
    <div class="brand"><h1>麦麦身体-健康手环</h1><span class="sub">此刻的生理状态</span></div>
    <div class="meta"><span class="day">{_esc(day_text)}</span><span class="ampm">{_esc(ampm)}</span></div>
  </header>

  <div class="grid-top">
    <div class="vitals">{tiles}</div>
    <aside class="side">
      <div class="clock">{hh}:{mm}</div>
      {weather_inner}
      <div class="date">{_esc(date_line)}</div>
    </aside>
  </div>

  <div class="grid-mid">
    {_panel("体感", bars, "panel-feel")}
    <section class="panel health"><div class="panel-title">健康</div>
      <div class="health-row">
        {_ring_svg(s.health / 100.0, p[health_tone], f"{s.health:.0f}", "", size=ring_size, track=p["track"], num_size=46)}
        <div class="mini">
          <div class="mini-row"><span>睡眠债</span><b class="t-{debt_tone}">{_debt:.1f}h</b></div>
          <div class="mini-row"><span>免疫</span><b class="t-{immune_tone_cls}">{_immune_word}</b></div>
          <div class="mini-row"><span>疼痛</span><b class="t-{pain_tone}">{_pain:.0f}</b></div>
        </div>
      </div>
      <div class="hint">{_esc("状态良好" if health_tone == "ok" else ("有点吃力" if health_tone == "warn" else "需要休息"))}</div>
    </section>
  </div>

  <div class="grid-bot">
    {_panel("消化 · 健康", gut_inner)}
    {_panel("睡眠", sleep_inner)}
  </div>
  {cycle_block}
  {flag}
  <div class="foot"><span>生理状态为仿真数据，不构成医学建议</span><span>lifebody</span></div>
</div>
</body></html>"""


# ---------------------------------------------------------------------------
# 风格分发（2026-12-12 新增）
# ---------------------------------------------------------------------------

def _norm_style(style) -> str:
    """非法 style 一律按 poster。"""

    text = str(style or "").strip().lower()
    return text if text in STYLES else "poster"


def _norm_size(size) -> str:
    text = str(size or "").strip().lower()
    return text if text in SIZES else "large"


def build_html(s, cycle_enabled: bool = False, theme: str = "dark",
               size: str = "large", day_no: float = 1.0,
               date_text: str = "", weekday_text: str = "",
               show_weather: bool = True, style: str = "poster") -> str:
    """把 BodyState 画成一张 PNG 卡片对应的 HTML。

    style: poster / monitor / journal / band（其它值按 poster）。
           band 是本文件里的原版式，theme 与 size 的行为一字未改；
           另外三种各有固定配色，忽略 theme，compact 时整张卡片用 CSS zoom 缩小。
    theme: 只对 band 生效（dark / light，其它值按 dark）
    size:  large / compact（其它值按 large）
    cycle_enabled: False 时不输出月经区块 —— 该功能默认关闭，界面上不该出现。
    """

    style = _norm_style(style)
    if style == "band":
        return _build_band_html(s, cycle_enabled=cycle_enabled, theme=theme, size=size,
                                day_no=day_no, date_text=date_text,
                                weekday_text=weekday_text, show_weather=show_weather)

    size = _norm_size(size)
    if style == "monitor":
        from .card_monitor import build_html as _build
    elif style == "journal":
        from .card_journal import build_html as _build
    else:
        from .card_poster import build_html as _build
    return _build(s, cycle_enabled=cycle_enabled, size=size, day_no=day_no,
                  date_text=date_text, weekday_text=weekday_text,
                  show_weather=show_weather)


def viewport_for(style, size) -> tuple[int, int]:
    """返回卡片自身的 (宽, 高) CSS 像素 —— 不含调用方要加的 40px 边距。

    band 沿用 SIZES（与改动前宿主的行为完全一致）；
    三种新风格 large 固定 900 宽，compact 靠 CSS zoom 缩到 780。
    高度按实测出图高度留了余量，宁可多留，也不要让宿主视口比卡片矮。
    """

    style = _norm_style(style)
    size = _norm_size(size)
    if style == "band":
        return SIZES[size]
    return (_NEW_WIDTH[size], _NEW_HEIGHT[style][size])
