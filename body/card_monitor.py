# -*- coding: utf-8 -*-
"""monitor 风格：医疗监护仪。深色底 + 青 / 黄 / 红三档色。

圆角 ≤4px、无阴影、1px 细线分区；数字一律等宽（Consolas）。
顶部状态带 + 心电波形带（内联 SVG 装饰，波形个数按真实心率推算）+
六体征带迷你标尺（正常带 + 当前值圆点）。

配色固定，忽略 theme；size=compact 时整张卡片用 CSS zoom 按 780/900 缩小，
不重排。全部样式内联在文档的 <style> 里，不引任何外部资源。
"""

from __future__ import annotations

from .card_common import esc, snapshot

_ZOOM_COMPACT = 780.0 / 900.0

# tone -> 颜色
_TONE = {"ok": "#5EEAD4", "warn": "#FBBF24", "bad": "#F87171"}

_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { margin: 0; padding: 20px; background: #0A0E13; color: #E6EDF5;
         font: 13px/1.5 "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", sans-serif;
         -webkit-font-smoothing: antialiased; }
  #card { width: 900px; margin: 0; background: #111922; color: #E6EDF5;
          border: 1px solid rgba(255,255,255,.07); border-radius: 4px; overflow: hidden; }
  .pad { padding: 0 23px; }
  .n { font-family: Consolas, "Courier New", monospace; font-variant-numeric: tabular-nums; }
  .lab { font-size: 11px; letter-spacing: .08em; color: #5C6B7E; }
  .c-ok { color: #5EEAD4; } .c-warn { color: #FBBF24; } .c-bad { color: #F87171; }
  .b-ok { background: #5EEAD4; } .b-warn { background: #FBBF24; } .b-bad { background: #F87171; }
  .dot { display: inline-block; width: 6px; height: 6px; border-radius: 1px;
         background: currentColor; flex: 0 0 auto; }

  .hd { display: flex; align-items: center; gap: 10px; padding: 16px 23px 14px;
        border-bottom: 1px solid rgba(255,255,255,.10); }
  .hd .mark { flex: 0 0 auto; display: block; }
  .hd h1 { margin: 0; font-size: 18px; font-weight: 700; letter-spacing: .04em; }
  .hd .sub { font-size: 12px; color: #8A99AD; letter-spacing: .04em; padding-left: 10px;
             border-left: 1px solid rgba(255,255,255,.10); }
  .hd .sp { flex: 1; }
  .hd .tag { display: flex; align-items: center; gap: 6px; font-family: Consolas, monospace;
             font-size: 11px; letter-spacing: .12em; color: #5C6B7E; }

  .alarm { padding: 9px 23px; background: rgba(248,113,113,.12); color: #F87171;
           font-size: 13px; border-bottom: 1px solid rgba(255,255,255,.10); }

  .band { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)) minmax(0,1.85fr);
          border-bottom: 1px solid rgba(255,255,255,.10); }
  .band .c { padding: 11px 14px 12px; border-left: 1px solid rgba(255,255,255,.07);
             min-width: 0; }
  .band .c:first-child { border-left: 0; padding-left: 23px; }
  .band .c:last-child { padding-right: 23px; }
  .band .v { display: flex; align-items: baseline; gap: 6px; margin-top: 3px;
             font-size: 16px; font-weight: 600; color: #E6EDF5; white-space: nowrap; }
  .band .v .u { font-size: 12px; font-weight: 400; color: #8A99AD; }
  .band .d { margin-top: 1px; font-size: 12px; color: #8A99AD; white-space: nowrap;
             overflow: hidden; text-overflow: ellipsis; }

  .ecg { padding: 9px 0 0; }
  .ecg-h { display: flex; align-items: center; gap: 8px; padding: 0 23px 6px; }
  .ecg-h .sp { flex: 1; }
  .ecg-h .r { font-family: Consolas, monospace; font-size: 11px; letter-spacing: .08em;
              color: #5C6B7E; }
  .ecg svg { display: block; width: 100%; height: 92px; }

  .sec-h { display: flex; align-items: center; gap: 10px; padding: 12px 23px 8px; }
  .sec-h .sp { flex: 1; height: 1px; background: rgba(255,255,255,.10); }
  .sec-h .r { font-size: 11px; letter-spacing: .08em; color: #5C6B7E; }

  .vitals { display: grid; grid-template-columns: repeat(3, minmax(0,1fr));
            border-top: 1px solid rgba(255,255,255,.10); }
  .vt { padding: 12px 16px 13px; border-bottom: 1px solid rgba(255,255,255,.07);
        border-left: 1px solid rgba(255,255,255,.07); min-width: 0; }
  .vt:nth-child(3n+1) { border-left: 0; padding-left: 23px; }
  .vt:nth-child(3n) { padding-right: 23px; }
  .vt-h { display: flex; align-items: center; gap: 8px; }
  .vt-h .st { margin-left: auto; display: flex; align-items: center; gap: 5px;
              font-size: 12px; white-space: nowrap; }
  .vt-b { display: flex; align-items: flex-end; justify-content: space-between; gap: 10px;
          margin-top: 5px; }
  .vt-v { display: flex; align-items: baseline; gap: 6px; white-space: nowrap; }
  .vt-v .big { font-family: Consolas, "Courier New", monospace;
               font-variant-numeric: tabular-nums; font-size: 30px; line-height: 1.05;
               font-weight: 600; color: #E6EDF5; }
  .vt-v .big.sm { font-size: 25px; }
  .vt-v .u { font-size: 12px; color: #8A99AD; }
  .vt .gauge { flex: 0 0 auto; display: block; width: 104px; height: 26px; }

  .feel { padding: 0 23px 12px; }
  .feel-row { display: flex; align-items: center; gap: 12px; padding: 5px 0; }
  .feel-row .fl { width: 34px; font-size: 12px; color: #8A99AD; flex: 0 0 auto; }
  .feel-row .bar { flex: 1; height: 6px; background: rgba(255,255,255,.07);
                   border-radius: 2px; overflow: hidden; }
  .feel-row .bar i { display: block; height: 100%; border-radius: 2px; }
  .feel-row .fv { width: 34px; text-align: right; font-family: Consolas, monospace;
                  font-variant-numeric: tabular-nums; font-size: 14px; font-weight: 600;
                  flex: 0 0 auto; }

  .quad { display: grid; grid-template-columns: repeat(4, minmax(0,1fr));
          border-top: 1px solid rgba(255,255,255,.10);
          border-bottom: 1px solid rgba(255,255,255,.10); }
  .q { padding: 11px 14px 12px; border-left: 1px solid rgba(255,255,255,.07); min-width: 0; }
  .q:first-child { border-left: 0; padding-left: 23px; }
  .q:last-child { padding-right: 23px; }
  .q .v { display: flex; align-items: baseline; gap: 5px; margin-top: 3px; white-space: nowrap; }
  .q .v .big { font-family: Consolas, "Courier New", monospace;
               font-variant-numeric: tabular-nums; font-size: 22px; line-height: 1.15;
               font-weight: 600; }
  .q .v .big.txt { font-family: "Microsoft YaHei", sans-serif; font-size: 19px; }
  .q .v .u { font-size: 12px; color: #8A99AD; }
  .q .s { display: flex; align-items: center; gap: 5px; margin-top: 2px; font-size: 12px;
          color: #8A99AD; }

  .tbl { padding: 0 23px 12px; }
  .tbl-row { display: grid; grid-template-columns: 88px minmax(0,1fr); align-items: baseline;
             gap: 12px; padding: 5px 0; border-top: 1px solid rgba(255,255,255,.07); }
  .tbl-row:first-child { border-top: 0; }
  .tbl-row .k { font-size: 12px; color: #8A99AD; }
  .tbl-row .val { font-size: 13px; color: #E6EDF5; min-width: 0; word-break: break-word; }
  .tbl-row .val .n { font-family: Consolas, monospace; font-variant-numeric: tabular-nums; }
  .tbl-row .val .sep { color: #5C6B7E; padding: 0 5px; }
  .tbl-row .val .dim { color: #8A99AD; }

  .ft { display: flex; align-items: center; gap: 10px; padding: 11px 23px 13px;
        border-top: 1px solid rgba(255,255,255,.10); font-size: 11px; color: #5C6B7E;
        letter-spacing: .04em; }
  .ft .sp { flex: 1; }
"""


def _tone(tone: str) -> str:
    return _TONE.get(tone, _TONE["ok"])


def _gauge(v: dict) -> str:
    """迷你标尺：灰底量程 + 亮色正常带 + 当前值圆点。全部来自真实字段。"""

    lo, hi = v["scale_lo"], v["scale_hi"]
    span = (hi - lo) or 1.0
    x0, x1 = 2.0, 102.0

    def _x(value: float) -> float:
        r = (float(value) - lo) / span
        return x0 + max(0.0, min(1.0, r)) * (x1 - x0)

    nx0, nx1 = _x(v["norm_lo"]), _x(v["norm_hi"])
    cx = _x(v["raw"])
    color = _tone(v["tone"])
    return (
        f'<svg class="gauge" viewBox="0 0 104 26" aria-hidden="true">'
        f'<line x1="{x0}" y1="13" x2="{x1}" y2="13" stroke="rgba(255,255,255,.12)" '
        f'stroke-width="2" stroke-linecap="round"/>'
        f'<line x1="{nx0:.1f}" y1="13" x2="{nx1:.1f}" y2="13" stroke="rgba(255,255,255,.30)" '
        f'stroke-width="5" stroke-linecap="round"/>'
        f'<line x1="{cx:.1f}" y1="5" x2="{cx:.1f}" y2="21" stroke="{color}" '
        f'stroke-width="2"/>'
        f'<circle cx="{cx:.1f}" cy="13" r="3.6" fill="{color}"/>'
        f'</svg>'
    )


def _ecg_path(hr: float) -> tuple[str, int]:
    """按真实心率推算一条装饰波形：6 秒走纸，搏动个数 = hr * 6 / 60。

    返回 (path d, 搏动个数)。这只是装饰，页面上标了「示意」。
    """

    beats = int(round(max(30.0, min(220.0, float(hr))) * 6.0 / 60.0))
    beats = max(3, min(16, beats))
    w = 852.0 / beats
    k = w / 106.0
    parts = ["M0,52"]
    for i in range(beats):
        x = i * w
        parts.append(
            f"L{x + 17 * k:.1f},52 Q{x + 24 * k:.1f},46.5 {x + 31 * k:.1f},52 "
            f"L{x + 37 * k:.1f},52 L{x + 40.5 * k:.1f},57 L{x + 44.5 * k:.1f},18 "
            f"L{x + 48.5 * k:.1f},62 L{x + 52 * k:.1f},52 L{x + 64 * k:.1f},52 "
            f"Q{x + 73 * k:.1f},41 {x + 82 * k:.1f},52 L{x + 106 * k:.1f},52"
        )
    return " ".join(parts), beats


def _ecg_svg(hr: float, tone: str) -> str:
    color = _tone(tone)
    d, _beats = _ecg_path(hr)
    return (
        '<svg viewBox="0 0 852 92" preserveAspectRatio="none" aria-hidden="true">'
        '<defs>'
        '<pattern id="ecggrid" width="26.5" height="23" patternUnits="userSpaceOnUse">'
        '<path d="M26.5 0H0V23" fill="none" stroke="rgba(255,255,255,.055)" stroke-width="1"/>'
        '</pattern>'
        f'<linearGradient id="ecgtrace" gradientUnits="userSpaceOnUse" x1="0" y1="0" '
        f'x2="852" y2="0">'
        f'<stop offset="0" stop-color="{color}" stop-opacity=".28"/>'
        f'<stop offset=".55" stop-color="{color}" stop-opacity=".75"/>'
        f'<stop offset="1" stop-color="{color}" stop-opacity="1"/>'
        '</linearGradient>'
        '</defs>'
        '<rect x="0" y="0" width="852" height="92" fill="url(#ecggrid)"/>'
        '<line x1="0" y1="52" x2="852" y2="52" stroke="rgba(255,255,255,.10)" '
        'stroke-width="1" stroke-dasharray="3 5"/>'
        f'<path fill="none" stroke="url(#ecgtrace)" stroke-width="1.6" '
        f'stroke-linejoin="round" stroke-linecap="round" d="{d}"/>'
        f'<line x1="848" y1="6" x2="848" y2="86" stroke="{color}" stroke-opacity=".30" '
        'stroke-width="1"/>'
        f'<rect x="845" y="49" width="6" height="6" fill="{color}"/>'
        '</svg>'
    )


def _band_cells(d: dict) -> tuple[str, str]:
    """顶部状态带。周期未启用时退成 4 格。"""

    cells = [
        '<div class="c"><div class="lab">时间</div>'
        f'<div class="v"><span class="n">{esc(d["clock_text"])}</span></div>'
        f'<div class="d">{esc(d["ampm"])}</div></div>',
        '<div class="c"><div class="lab">日期</div>'
        f'<div class="v"><span class="n">{esc(d["date_text"] or "—")}</span></div>'
        f'<div class="d">{esc(d["weekday_text"] or "—")}</div></div>',
    ]
    if d["cycle"]:
        c = d["cycle"]
        cells.append(
            '<div class="c"><div class="lab">周期</div>'
            f'<div class="v">第 <span class="n">{esc(c["day_text"])}</span>'
            '<span class="u">天</span></div>'
            f'<div class="d">{esc(c["phase_name"])}</div></div>'
        )
    cells.append(
        '<div class="c"><div class="lab">健康</div>'
        f'<div class="v"><span class="n c-{d["health_tone"]}">{esc(d["health_text"])}</span>'
        '<span class="u">/100</span></div>'
        f'<div class="d c-{d["health_tone"]}">{esc(d["health_word"])}</div></div>'
    )
    w = d["weather"]
    if w:
        extra = f'{w["where"]} · 体感 <span class="n">{w["feels_text"]}</span>℃'
        if w["humidity"] > 0.0:
            extra += f' · 湿度 <span class="n">{w["humidity"]:.0f}</span>%'
        weather_cell = (
            '<div class="c"><div class="lab">天气</div>'
            f'<div class="v"><span class="n">{esc(w["temp_text"])}</span>'
            '<span class="u">℃</span></div>'
            f'<div class="d">{extra}</div></div>'
        )
    else:
        weather_cell = ('<div class="c"><div class="lab">天气</div>'
                        '<div class="v"><span class="n">—</span></div>'
                        '<div class="d">天气未更新</div></div>')
    cells.append(weather_cell)
    cols = "repeat(%d, minmax(0,1fr)) minmax(0,1.85fr)" % (len(cells) - 1)
    return "".join(cells), cols


def _vital_cells(vitals) -> str:
    out = []
    for v in vitals:
        tone = v["tone"]
        big_cls = "big sm" if len(v["value"]) > 4 else "big"
        out.append(
            f'<div class="vt"><div class="vt-h"><span class="lab">{esc(v["label"])}</span>'
            f'<span class="st c-{tone}"><i class="dot"></i>{esc(v["word"])}</span></div>'
            f'<div class="vt-b"><div class="vt-v">'
            f'<span class="{big_cls}">{esc(v["value"])}</span>'
            f'<span class="u">{esc(v["unit"])}</span></div>{_gauge(v)}</div></div>'
        )
    return "".join(out)


def _feel_rows(feels) -> str:
    rows = []
    for f in feels:
        tone = f["tone"]
        rows.append(
            f'<div class="feel-row"><span class="fl">{esc(f["label"])}</span>'
            f'<span class="bar"><i class="b-{tone}" style="width:{f["value"]:.1f}%"></i></span>'
            f'<span class="fv c-{tone}">{f["value"]:.0f}</span></div>'
        )
    return "".join(rows)


def _tbl(rows) -> str:
    out = []
    for k, val in rows:
        out.append(f'<div class="tbl-row"><span class="k">{esc(k)}</span>'
                   f'<span class="val">{val}</span></div>')
    return "".join(out)


def build(d: dict, compact: bool = False) -> str:
    """按 monitor 版式把 snapshot() 的结果排成整份 HTML。"""

    css = _CSS
    if compact:
        css = f"#card {{ zoom: {_ZOOM_COMPACT:.5f}; }}\n" + css

    hr_item = next((v for v in d["vitals"] if v["key"] == "hr"), None)
    hr = hr_item["raw"] if hr_item else 70.0
    hr_tone = hr_item["tone"] if hr_item else "ok"

    band_html, band_cols = _band_cells(d)
    alarm = f'<div class="alarm">{esc(d["flag"])}</div>' if d["flag"] else ""

    sleep = d["sleep"]
    gut_rows = [
        ("胃内容物", f'<span class="n">{esc(d["gastric_text"])}</span> mL'
                     f'<span class="sep">·</span>{esc(d["gut_note"])}'),
        ("最近一餐", esc(d["meal"])),
    ]
    if sleep["has_struct"]:
        sleep_rows = [
            ("时长", f'<span class="n">{esc(sleep["hours_text"])}</span> h'
                     f'<span class="sep">/</span><span class="dim">目标</span> '
                     f'<span class="n">{sleep["goal"]:.0f}</span> h'),
            ("当前阶段", esc(sleep["stage_text"])),
            ("最近分期", f'浅睡 <span class="n">{esc(sleep["light_text"])}</span>h'
                         f'<span class="sep">/</span>深睡 '
                         f'<span class="n">{esc(sleep["deep_text"])}</span>h'
                         f'<span class="sep">/</span>REM '
                         f'<span class="n">{esc(sleep["rem_text"])}</span>h'),
            ("质量", f'<span class="n">{esc(sleep["quality_text"])}</span> 分'
                     f'<span class="sep">·</span>夜醒 '
                     f'<span class="n">{esc(sleep["wakes_text"])}</span> 次'),
        ]
    else:
        sleep_rows = [
            ("时长", f'<span class="n">{esc(sleep["hours_text"])}</span> h'
                     f'<span class="sep">/</span><span class="dim">目标</span> '
                     f'<span class="n">{sleep["goal"]:.0f}</span> h'),
            ("当前阶段", esc(sleep["stage_text"])),
            ("睡眠结构", '<span class="dim">将在第一次睡眠后记录</span>'),
        ]

    cycle_block = ""
    if d["cycle"]:
        c = d["cycle"]
        cycle_rows = [
            ("周期", f'第 <span class="n">{esc(c["day_text"])}</span> 天'
                     f'<span class="sep">·</span>{esc(c["phase_name"])}'),
            ("相位", f'{esc(c["phase_name"])}<span class="sep">·</span>'
                     f'{esc(c["uterus_name"])}'),
            ("周期长度", f'<span class="n">{esc(c["length_text"])}</span> 天'),
            ("激素", f'雌激素 <span class="n">{esc(c["estrogen_text"])}</span>'
                     f'<span class="sep">/</span>孕激素 '
                     f'<span class="n">{esc(c["progesterone_text"])}</span>'),
            ("疼痛", f'<span class="n">{esc(c["pain_text"])}</span>/100'),
        ]
        cycle_block = (
            '<div class="sec-h"><span class="lab">月经周期</span><span class="sp"></span>'
            '<span class="r">CYCLE</span></div>'
            f'<section class="tbl">{_tbl(cycle_rows)}</section>'
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head>
<body>
<div id="card">
  <header class="hd">
    <svg class="mark" width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
      <rect x="0.5" y="0.5" width="21" height="21" rx="3" fill="none" stroke="rgba(255,255,255,.14)"/>
      <path d="M3 12h3.6l1.9-5.4 2.9 9.8 2-6.4 1.4 2H19" fill="none" stroke="#5EEAD4"
            stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>
    </svg>
    <h1>麦麦身体</h1>
    <span class="sub">此刻的生理状态</span>
    <span class="sp"></span>
    <span class="tag"><i class="dot c-ok"></i>LIVE</span>
  </header>
  {alarm}
  <section class="band" style="grid-template-columns:{band_cols}">{band_html}</section>

  <section class="ecg">
    <div class="ecg-h">
      <span class="lab">心电波形</span>
      <span class="lab" style="color:#8A99AD">示意</span>
      <span class="sp"></span>
      <span class="r">ECG · <span class="c-{hr_tone}">{hr:.0f}</span> bpm</span>
    </div>
    <div class="pad">{_ecg_svg(hr, hr_tone)}</div>
  </section>

  <div class="sec-h"><span class="lab">体征</span><span class="sp"></span>
    <span class="r">标尺 = 正常带 · 圆点 = 当前值</span></div>
  <section class="vitals">{_vital_cells(d['vitals'])}</section>

  <div class="sec-h"><span class="lab">体感</span><span class="sp"></span>
    <span class="r">0 – 100</span></div>
  <section class="feel">{_feel_rows(d['feels'])}</section>

  <section class="quad">
    <div class="q"><div class="lab">健康</div>
      <div class="v"><span class="big c-{d['health_tone']}">{esc(d['health_text'])}</span><span class="u">/100</span></div>
      <div class="s c-{d['health_tone']}"><i class="dot"></i>{esc(d['health_word'])}</div></div>
    <div class="q"><div class="lab">睡眠债</div>
      <div class="v"><span class="big c-{d['debt_tone']}">{esc(d['debt_text'])}</span><span class="u">h</span></div>
      <div class="s c-{d['debt_tone']}"><i class="dot"></i>{esc(d['debt_word'])}</div></div>
    <div class="q"><div class="lab">免疫</div>
      <div class="v"><span class="big txt c-{d['immune_tone']}">{esc(d['immune_word'])}</span></div>
      <div class="s c-{d['immune_tone']}"><i class="dot"></i>{esc(d['immune_desc'])}</div></div>
    <div class="q"><div class="lab">疼痛</div>
      <div class="v"><span class="big c-{d['pain_tone']}">{esc(d['pain_text'])}</span></div>
      <div class="s c-{d['pain_tone']}"><i class="dot"></i>{esc(d['pain_word'])}</div></div>
  </section>

  <div class="sec-h"><span class="lab">消化</span><span class="sp"></span>
    <span class="r">DIGESTION</span></div>
  <section class="tbl">{_tbl(gut_rows)}</section>

  <div class="sec-h"><span class="lab">睡眠</span><span class="sp"></span>
    <span class="r">SLEEP</span></div>
  <section class="tbl">{_tbl(sleep_rows)}</section>
  {cycle_block}

  <footer class="ft">
    <span>生理状态为仿真数据，不构成医学建议</span>
    <span class="sp"></span>
    <span class="n">MAIBOT · BODY · MONITOR</span>
  </footer>
</div>
</body></html>"""


def build_html(s, cycle_enabled: bool = False, size: str = "large", day_no: float = 1.0,
               date_text: str = "", weekday_text: str = "",
               show_weather: bool = True) -> str:
    """对外入口：读一次快照再排版。"""

    d = snapshot(s, cycle_enabled=cycle_enabled, day_no=day_no,
                 date_text=date_text, weekday_text=weekday_text,
                 show_weather=show_weather)
    return build(d, compact=(size == "compact"))
