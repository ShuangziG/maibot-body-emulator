# -*- coding: utf-8 -*-
"""journal 风格：暖纸手账。暖纸底 + 衬线标题 + 朱红 / 墨绿 / 赭黄 / 绛红。

圆角 10~14px、极轻阴影；像一页手账，分区带编号
（01 体征 / 02 体感 / 03 睡眠 / 04 消化 / 05 周期）。

配色固定，忽略 theme；size=compact 时整张卡片用 CSS zoom 按 780/900 缩小，
不重排。全部样式内联在文档的 <style> 里，不引任何外部资源。
"""

from __future__ import annotations

from .card_common import esc, snapshot

_ZOOM_COMPACT = 780.0 / 900.0

_TONE = {"ok": "#2F6B55", "warn": "#C98A1E", "bad": "#C2452D"}
_TONE_BG = {"ok": "rgba(47,107,85,.06)", "warn": "rgba(201,138,30,.06)",
            "bad": "rgba(194,69,45,.06)"}
_TONE_LINE = {"ok": "rgba(47,107,85,.35)", "warn": "rgba(201,138,30,.5)",
              "bad": "rgba(194,69,45,.5)"}

_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { margin: 0; padding: 20px; background-color: #F4EFE6; color: #1C1A17;
         font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
         -webkit-font-smoothing: antialiased; }
  #card { width: 900px; margin: 0; background: #FBF8F2; border: 1px solid #E2D9C8;
          border-radius: 14px; box-shadow: 0 1px 0 #fff inset, 0 8px 24px rgba(60,40,20,.06);
          padding: 30px 36px 22px; color: #1C1A17; }
  .serif { font-family: "Songti SC", "SimSun", "STSong", serif; }

  .head { display: flex; align-items: flex-start; gap: 14px; }
  .mark { flex: none; margin-top: 2px; display: block; }
  .head h1 { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 31px;
             font-weight: 700; letter-spacing: 1px; line-height: 1.2; }
  .head .sub { font-size: 13.5px; color: #6E6357; margin-top: 3px; letter-spacing: .5px; }
  .weather { margin-left: auto; align-self: center; font-size: 13px; color: #6E6357;
             border: 1px solid #E2D9C8; border-radius: 999px; padding: 6px 14px;
             background: #F4EFE6; white-space: nowrap; }
  .weather b { color: #1C1A17; font-weight: 600; }
  .flag { margin-top: 14px; padding: 9px 14px; border-radius: 10px; font-size: 14px;
          color: #C2452D; background: rgba(194,69,45,.08);
          border: 1px solid rgba(194,69,45,.35); }

  .dayrow { display: flex; align-items: baseline; margin: 18px 0 16px;
            border-top: 1px solid #E2D9C8; border-bottom: 1px solid #E2D9C8;
            padding: 13px 0; }
  .dcell { display: flex; align-items: baseline; gap: 10px; padding: 0 22px; }
  .dcell:first-child { padding-left: 0; }
  .dcell + .dcell { border-left: 1px solid #E2D9C8; }
  .dcell .big { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 33px;
                font-weight: 700; line-height: 1; letter-spacing: .5px; }
  .dcell .big.mid { font-size: 26px; }
  .dcell .sm { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 15px;
               color: #6E6357; }

  .ov { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 6px; }
  .ov .t { border: 1px solid #E2D9C8; border-radius: 12px; padding: 11px 13px 10px;
           background: #F4EFE6; display: flex; flex-direction: column; min-width: 0; }
  .ov .k { font-size: 12.5px; color: #6E6357; display: flex; align-items: center; gap: 6px; }
  .ov .v { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 25px;
           font-weight: 700; line-height: 1.25; margin-top: 1px; white-space: nowrap; }
  .ov .v small { font-family: "Microsoft YaHei", sans-serif; font-size: 12.5px;
                 font-weight: 400; color: #6E6357; margin-left: 3px; }
  .ov .v .st { font-family: "Microsoft YaHei", sans-serif; font-size: 12px; font-weight: 400;
               margin-left: 9px; white-space: nowrap; }
  .dot { width: 7px; height: 7px; border-radius: 50%; flex: none; display: inline-block; }
  .ok { color: #2F6B55; } .warn { color: #C98A1E; } .bad { color: #C2452D; }
  .dot.ok { background: #2F6B55; } .dot.warn { background: #C98A1E; }
  .dot.bad { background: #C2452D; }

  .sec { margin-top: 20px; }
  .sec-h { display: flex; align-items: center; gap: 10px; margin-bottom: 11px; }
  .sec-h .no { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 15px;
               color: #E8552D; letter-spacing: 1px; }
  .sec-h .nm { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 19px;
               font-weight: 700; letter-spacing: 1px; }
  .sec-h .ln { flex: 1; height: 1px; background: #E2D9C8; }

  .vitals { display: grid; grid-template-columns: repeat(3, 1fr); gap: 11px; }
  .vital { border: 1px solid #E2D9C8; border-radius: 12px; padding: 11px 14px 10px;
           background: #F4EFE6; min-width: 0; }
  .vital .vk { font-size: 12.5px; color: #6E6357; }
  .vital .vv { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 29px;
               font-weight: 700; line-height: 1.2; margin-top: 1px; white-space: nowrap; }
  .vital .vv .u { font-family: "Microsoft YaHei", sans-serif; font-size: 12.5px;
                 font-weight: 400; color: #6E6357; margin-left: 4px; }
  .vital .vs { font-size: 12px; margin-top: 2px; display: flex; align-items: center;
               gap: 5px; }
  .vital.warn { border-color: rgba(201,138,30,.5); background: rgba(201,138,30,.06); }
  .vital.warn .vv { color: #C98A1E; }
  .vital.bad { border-color: rgba(194,69,45,.5); background: rgba(194,69,45,.06); }
  .vital.bad .vv { color: #C2452D; }

  .feels { display: grid; grid-template-columns: repeat(4, 1fr); gap: 11px; }
  .feel { border: 1px solid #E2D9C8; border-radius: 12px; padding: 11px 14px 12px;
          background: #F4EFE6; min-width: 0; }
  .feel .fk { font-size: 12.5px; color: #6E6357; display: flex; align-items: center;
              gap: 6px; }
  .feel .fv { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 29px;
              font-weight: 700; line-height: 1.2; margin-top: 1px; }
  .feel .bar { height: 5px; border-radius: 99px; background: #E9E1D2; margin-top: 7px;
               overflow: hidden; }
  .feel .bar i { display: block; height: 100%; border-radius: 99px; }
  .feel.warn { border-color: rgba(201,138,30,.5); background: rgba(201,138,30,.06); }
  .feel.warn .fv { color: #C98A1E; }
  .feel.bad { border-color: rgba(194,69,45,.5); background: rgba(194,69,45,.06); }
  .feel.bad .fv { color: #C2452D; }

  .two { display: grid; grid-template-columns: 270px 1fr; gap: 11px; }
  .bigbox { border: 1px solid #E2D9C8; border-radius: 12px; padding: 12px 16px;
            background: #F4EFE6; min-width: 0; }
  .bigbox .k { font-size: 12.5px; color: #6E6357; }
  .bigbox .v { font-family: "Songti SC", "SimSun", "STSong", serif; font-size: 38px;
               font-weight: 700; line-height: 1.15; }
  .bigbox .v small { font-family: "Microsoft YaHei", sans-serif; font-size: 13px;
                     font-weight: 400; color: #6E6357; margin-left: 4px; }
  .bigbox .of { font-size: 12.5px; color: #6E6357; margin-top: 2px; }
  .rows { border: 1px solid #E2D9C8; border-radius: 12px; padding: 11px 16px;
          background: #F4EFE6; display: flex; flex-direction: column;
          justify-content: center; gap: 7px; min-width: 0; }
  .row { display: flex; align-items: baseline; gap: 10px; font-size: 13.5px; min-width: 0; }
  .row .k { color: #6E6357; width: 74px; flex: none; }
  .row .v { color: #1C1A17; font-weight: 600; min-width: 0; word-break: break-word; }
  .row .sep { color: #A2958A; }
  .chips { display: flex; gap: 8px; flex-wrap: wrap; }
  .chip { border: 1px solid #E2D9C8; border-radius: 999px; padding: 3px 11px;
          font-size: 12.5px; color: #6E6357; background: #FBF8F2; }
  .chip b { color: #1C1A17; font-family: "Songti SC", "SimSun", "STSong", serif;
            font-size: 14px; margin-left: 4px; }
  .dig .rows .v { font-size: 15px; }
  .cyc .rows { display: grid; grid-template-columns: 1fr 1fr; gap: 7px 18px;
               align-content: center; }
  .cyc .row .k { width: 64px; }

  footer { margin-top: 20px; padding-top: 12px; border-top: 1px solid #E2D9C8;
           font-size: 12px; color: #A2958A; text-align: center; letter-spacing: .5px; }
"""


def _tone(tone: str) -> str:
    return _TONE.get(tone, _TONE["ok"])


def _weather_pill(w) -> str:
    if not w:
        return '<div class="weather">天气未更新</div>'
    bits = [f'天气 <b>{esc(w["temp_text"])}℃</b>', w["where"],
            f'体感 <b>{esc(w["feels_text"])}℃</b>']
    if w["humidity"] > 0.0:
        bits.append(f'湿度 <b>{w["humidity"]:.0f}%</b>')
    if w["wind"] > 0.0:
        bits.append(f'风速 <b>{w["wind"]:.1f} m/s</b>')
    return f'<div class="weather">{" · ".join(bits)}</div>'


def _sec(no: str, name: str, inner: str, cls: str = "") -> str:
    c = f' class="sec {cls}"' if cls else ' class="sec"'
    return (f'<section{c}><div class="sec-h"><span class="no">{no}</span>'
            f'<span class="nm">{esc(name)}</span><span class="ln"></span></div>{inner}</section>')


def _vital_cards(vitals) -> str:
    out = []
    for v in vitals:
        tone = v["tone"]
        cls = f'vital {tone}' if tone in ("warn", "bad") else "vital"
        out.append(
            f'<div class="{cls}"><div class="vk">{esc(v["label"])}</div>'
            f'<div class="vv">{esc(v["value"])}<span class="u">{esc(v["unit"])}</span></div>'
            f'<div class="vs {tone}"><i class="dot {tone}"></i>{esc(v["word"])}</div></div>'
        )
    return "".join(out)


def _feel_cards(feels) -> str:
    out = []
    for f in feels:
        tone = f["tone"]
        cls = f'feel {tone}' if tone in ("warn", "bad") else "feel"
        out.append(
            f'<div class="{cls}"><div class="fk"><i class="dot {tone}"></i>'
            f'{esc(f["label"])}</div><div class="fv">{f["value"]:.0f}</div>'
            f'<div class="bar"><i style="width:{f["value"]:.1f}%;'
            f'background:{_tone(tone)}"></i></div></div>'
        )
    return "".join(out)


def build(d: dict, compact: bool = False) -> str:
    """按 journal 版式把 snapshot() 的结果排成整份 HTML。"""

    css = _CSS
    if compact:
        css = f"#card {{ zoom: {_ZOOM_COMPACT:.5f}; }}\n" + css

    sleep = d["sleep"]
    if sleep["has_struct"]:
        sleep_rows = (
            f'<div class="row"><span class="k">当前阶段</span>'
            f'<span class="v">{esc(sleep["stage_text"])}</span></div>'
            f'<div class="row"><span class="k">分期</span><span class="chips">'
            f'<span class="chip">浅睡<b>{esc(sleep["light_text"])}h</b></span>'
            f'<span class="chip">深睡<b>{esc(sleep["deep_text"])}h</b></span>'
            f'<span class="chip">REM<b>{esc(sleep["rem_text"])}h</b></span></span></div>'
            f'<div class="row"><span class="k">质量</span>'
            f'<span class="v">{esc(sleep["quality_text"])} 分</span><span class="sep">·</span>'
            f'<span class="v">夜醒 {esc(sleep["wakes_text"])} 次</span></div>'
        )
    else:
        sleep_rows = (
            f'<div class="row"><span class="k">当前阶段</span>'
            f'<span class="v">{esc(sleep["stage_text"])}</span></div>'
            '<div class="row"><span class="k">睡眠结构</span>'
            '<span class="v">将在第一次睡眠后记录</span></div>'
        )

    sleep_sec = _sec("03", "睡眠",
                     f'<div class="two"><div class="bigbox">'
                     f'<div class="k">最近一夜</div>'
                     f'<div class="v">{esc(sleep["hours_text"])}<small>h</small></div>'
                     f'<div class="of">/ 目标 {sleep["goal"]:.0f} h</div></div>'
                     f'<div class="rows">{sleep_rows}</div></div>')

    gut_sec = _sec("04", "消化",
                   f'<div class="two dig"><div class="bigbox">'
                   f'<div class="k">胃内容物</div>'
                   f'<div class="v">{esc(d["gastric_text"])}<small>mL</small></div>'
                   f'<div class="of">{esc(d["gut_note"])}</div></div>'
                   f'<div class="rows"><div class="row"><span class="k">最近一餐</span>'
                   f'<span class="v">{esc(d["meal"])}</span></div></div></div>')

    cycle_sec = ""
    if d["cycle"]:
        c = d["cycle"]
        cycle_sec = _sec(
            "05", "周期",
            f'<div class="two cyc"><div class="bigbox">'
            f'<div class="k">月经周期</div>'
            f'<div class="v">第 {esc(c["day_text"])}<small>天</small></div>'
            f'<div class="of">{esc(c["phase_name"])}</div></div>'
            f'<div class="rows">'
            f'<div class="row"><span class="k">相位</span>'
            f'<span class="v">{esc(c["phase_name"])} · {esc(c["uterus_name"])}</span></div>'
            f'<div class="row"><span class="k">周期长度</span>'
            f'<span class="v">{esc(c["length_text"])} 天</span></div>'
            f'<div class="row"><span class="k">激素</span>'
            f'<span class="v">雌 {esc(c["estrogen_text"])} / 孕 '
            f'{esc(c["progesterone_text"])}</span></div>'
            f'<div class="row"><span class="k">疼痛</span>'
            f'<span class="v">{esc(c["pain_text"])}/100</span></div>'
            f'</div></div>')

    flag = f'<div class="flag">{esc(d["flag"])}</div>' if d["flag"] else ""
    date_bits = []
    if d["date_text"]:
        date_bits.append(f'<span class="big">{esc(d["date_text"])}</span>')
    if d["weekday_text"]:
        date_bits.append(f'<span class="sm">{esc(d["weekday_text"])}</span>')
    if not date_bits:
        date_bits.append('<span class="big">—</span>')

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head>
<body>
<div id="card">
  <div class="head">
    <svg class="mark" width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
      <path d="M18 31C8.5 23.5 4 18.4 4 13.2A7 7 0 0 1 18 10.8 7 7 0 0 1 32 13.2C32 18.4 27.5 23.5 18 31z"
            fill="none" stroke="#E8552D" stroke-width="1.8" stroke-linejoin="round"/>
      <path d="M8 15.5h5l2-4.5 3.2 8.5 2.3-4h7.5" fill="none" stroke="#E8552D"
            stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>
    <div>
      <h1>麦麦身体</h1>
      <div class="sub">此刻的生理状态</div>
    </div>
    {_weather_pill(d['weather'])}
  </div>
  {flag}

  <div class="dayrow">
    <div class="dcell">{''.join(date_bits)}</div>
    <div class="dcell"><span class="big">{esc(d['clock_text'])}</span><span class="sm">{esc(d['ampm'])}</span></div>
    <div class="dcell"><span class="big mid">{esc(d['day_no_text'])}</span></div>
  </div>

  <div class="ov">
    <div class="t"><div class="k"><i class="dot {d['health_tone']}"></i>健康</div>
      <div class="v">{esc(d['health_text'])}<small>/100</small>
        <span class="st {d['health_tone']}">{esc(d['health_word'])}</span></div></div>
    <div class="t"><div class="k"><i class="dot {d['debt_tone']}"></i>睡眠债</div>
      <div class="v">{esc(d['debt_text'])}<small>h</small>
        <span class="st {d['debt_tone']}">{esc(d['debt_word'])}</span></div></div>
    <div class="t"><div class="k"><i class="dot {d['immune_tone']}"></i>免疫</div>
      <div class="v">{esc(d['immune_word'])}
        <span class="st {d['immune_tone']}">{esc(d['immune_desc'])}</span></div></div>
    <div class="t"><div class="k"><i class="dot {d['pain_tone']}"></i>疼痛</div>
      <div class="v">{esc(d['pain_text'])}
        <span class="st {d['pain_tone']}">{esc(d['pain_word'])}</span></div></div>
  </div>

  {_sec("01", "体征", f'<div class="vitals">{_vital_cards(d["vitals"])}</div>')}
  {_sec("02", "体感", f'<div class="feels">{_feel_cards(d["feels"])}</div>')}
  {sleep_sec}
  {gut_sec}
  {cycle_sec}

  <footer>生理状态为仿真数据，不构成医学建议</footer>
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
