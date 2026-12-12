# -*- coding: utf-8 -*-
"""poster 风格：大字报。纸白底 + 墨黑字 + 唯一强调色信号红。

不用圆角、不用阴影，用 3~4px 粗黑横线分区；巨大的钟点与健康分，
六个体征排成粗线表格，体感是横向粗条，睡眠 / 消化 / 月经压成底部三栏。

配色固定，忽略 theme；size=compact 时整张卡片用 CSS zoom 按 780/900 缩小，
不重排。全部样式内联在文档的 <style> 里，不引任何外部资源。
"""

from __future__ import annotations

from .card_common import esc, snapshot

# 设计稿配色（写死，不走 theme）
_PAPER = "#F5F1E8"
_INK = "#101010"
_RED = "#FF3B30"

# compact 时整张卡片等比缩到 780 宽
_ZOOM_COMPACT = 780.0 / 900.0

_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { margin: 0; padding: 20px; background: #F5F1E8; color: #101010;
         font-family: "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", sans-serif;
         line-height: 1.35; -webkit-font-smoothing: antialiased; }
  #card { width: 900px; margin: 0; padding: 30px 40px 22px; background: #F5F1E8;
          color: #101010; }
  .mono { font-family: Consolas, "Courier New", monospace; }
  .r4 { height: 4px; background: #101010; }
  .r3 { height: 3px; background: #101010; }
  .r1 { height: 1px; background: #101010; }
  .lab { font-size: 12px; font-weight: 700; letter-spacing: .24em; }
  .mk { display: inline-block; font: 700 11px/1 Consolas, "Courier New", monospace;
        letter-spacing: .14em; padding: 4px 6px 3px; border: 2px solid #101010;
        color: #101010; }
  .mk-warn { border-color: #FF3B30; color: #FF3B30; }
  .mk-bad { background: #FF3B30; border-color: #FF3B30; color: #F5F1E8; }
  .st-warn { color: #FF3B30; }

  .mast { display: flex; align-items: flex-end; justify-content: space-between;
          padding-bottom: 12px; }
  .mast-t { font-size: 46px; font-weight: 900; letter-spacing: .10em; line-height: 1; }
  .mast-s { font-size: 13px; font-weight: 700; letter-spacing: .32em; padding-bottom: 4px; }
  .kicker { font-size: 15px; font-weight: 700; letter-spacing: .14em; padding: 10px 0 4px; }
  .flag { margin: 10px 0 2px; padding: 9px 14px; background: #FF3B30; color: #F5F1E8;
          font-size: 16px; font-weight: 700; letter-spacing: .06em; }

  .timerow { display: flex; align-items: flex-end; gap: 26px; padding-bottom: 18px; }
  .time { font-size: 168px; font-weight: 700; line-height: .84; letter-spacing: -.02em; }
  .tstack { flex: 1; min-width: 0; padding-bottom: 6px; }
  .ts { display: flex; align-items: baseline; gap: 12px; padding: 9px 0;
        border-bottom: 1px solid #101010; }
  .ts:first-child { border-top: 1px solid #101010; }
  .ts .lab { flex: none; width: 44px; }
  .tsv { font-size: 15px; font-weight: 700; min-width: 0; word-break: break-word; }

  .health { display: flex; gap: 26px; padding: 14px 0 16px; }
  .h-l { width: 470px; flex: none; }
  .h-num { display: flex; align-items: flex-end; gap: 10px; margin-top: 2px; }
  .h-big { font-size: 196px; font-weight: 700; line-height: .86; letter-spacing: -.03em; }
  .h-of { font-size: 40px; font-weight: 700; line-height: 1; padding-bottom: 20px; }
  .h-word { display: flex; align-items: center; gap: 12px; font-size: 28px;
            font-weight: 900; color: #FF3B30; margin-top: 4px; }
  .h-word.ok { color: #101010; }
  .h-r { flex: 1; min-width: 0; border-left: 1px solid #101010; padding-left: 24px;
         display: flex; flex-direction: column; }
  .h-row { display: flex; align-items: center; gap: 12px; padding: 11px 0;
           border-bottom: 1px solid #101010; flex: 1; }
  .h-row:first-child { border-top: 1px solid #101010; }
  .h-row .k { font-size: 13px; font-weight: 700; letter-spacing: .16em; width: 62px;
              flex: none; }
  .h-row .v { flex: 1; font-size: 28px; font-weight: 700; line-height: 1.1; min-width: 0; }

  .sech { display: flex; align-items: baseline; justify-content: space-between;
          padding: 10px 0 8px; }

  .vt-row { display: grid; grid-template-columns: 132px 1fr 132px 196px;
            align-items: baseline; padding: 7px 0; border-bottom: 1px solid #101010; }
  .vt-k { font-size: 13px; font-weight: 700; letter-spacing: .2em; }
  .vt-v { font-size: 46px; font-weight: 700; line-height: 1.05; white-space: nowrap; }
  .vt-u { font-size: 17px; font-weight: 700; }
  .vt-s { font-size: 17px; font-weight: 700; text-align: right; letter-spacing: .06em; }

  .fb-row { display: grid; grid-template-columns: 132px 1fr 86px 86px;
            align-items: center; gap: 14px; padding: 9px 0;
            border-bottom: 1px solid #101010; }
  .fb-k { font-size: 13px; font-weight: 700; letter-spacing: .2em; }
  .fb-bar { height: 20px; border: 2px solid #101010; }
  .fb-bar i { display: block; height: 100%; background: #101010; }
  .fb-bar.warn i, .fb-bar.bad i { background: #FF3B30; }
  .fb-v { font-size: 30px; font-weight: 700; line-height: 1; text-align: right; }
  .fb-m { text-align: right; }

  .cols { display: grid; grid-template-columns: 1fr 1fr 1fr; }
  .col { padding: 14px 22px 8px; min-width: 0; }
  .col:first-child { padding-left: 0; }
  .col:last-child { padding-right: 0; }
  .col + .col { border-left: 1px solid #101010; }
  .col-h { margin-bottom: 10px; }
  .cr { padding: 8px 0 9px; border-bottom: 1px solid #101010; }
  .col-h + .cr { border-top: 1px solid #101010; }
  .cr .k { display: block; font-size: 12px; font-weight: 700; letter-spacing: .16em;
           margin-bottom: 3px; }
  .cr .v { display: block; font-size: 17px; font-weight: 700; line-height: 1.25;
           word-break: break-word; }
  .cr .v.mono { font-size: 18px; }

  .foot { display: flex; justify-content: space-between; align-items: center;
          padding-top: 12px; font-size: 12px; font-weight: 700; letter-spacing: .14em; }
"""


def _mark(tone: str) -> str:
    """tone -> OK / WARN / BAD 小方标。"""

    if tone == "bad":
        return '<span class="mk mk-bad">BAD</span>'
    if tone == "warn":
        return '<span class="mk mk-warn">WARN</span>'
    return '<span class="mk">OK</span>'


def _weather_text(w) -> str:
    if not w:
        return "天气未更新"
    bits = [f"{w['temp_text']}℃", w["where"], f"体感 {w['feels_text']}℃"]
    if w["humidity"] > 0.0:
        bits.append(f"湿度 {w['humidity']:.0f}%")
    if w["wind"] > 0.0:
        bits.append(f"风速 {w['wind']:.1f} m/s")
    return " · ".join(bits)


def _vitals_rows(vitals) -> str:
    rows = []
    for v in vitals:
        cls = "vt-s st-warn" if v["tone"] in ("warn", "bad") else "vt-s"
        rows.append(
            f'<div class="vt-row"><div class="vt-k">{esc(v["label"])}</div>'
            f'<div class="vt-v mono">{esc(v["value"])}</div>'
            f'<div class="vt-u mono">{esc(v["unit"])}</div>'
            f'<div class="{cls}">{esc(v["word"])}</div></div>'
        )
    return "".join(rows)


def _feel_rows(feels) -> str:
    rows = []
    for f in feels:
        tone = f["tone"]
        bar_cls = "fb-bar warn" if tone in ("warn", "bad") else "fb-bar"
        rows.append(
            f'<div class="fb-row"><div class="fb-k">{esc(f["label"])}</div>'
            f'<div class="{bar_cls}"><i style="width:{f["value"]:.1f}%"></i></div>'
            f'<div class="fb-v mono">{f["value"]:.0f}</div>'
            f'<div class="fb-m">{_mark(tone)}</div></div>'
        )
    return "".join(rows)


def _col(title: str, rows) -> str:
    body = []
    for k, v, mono in rows:
        cls = "v mono" if mono else "v"
        body.append(f'<div class="cr"><span class="k">{esc(k)}</span>'
                    f'<span class="{cls}">{esc(v)}</span></div>')
    return (f'<div class="col"><div class="lab col-h">{esc(title)}</div>'
            + "".join(body) + "</div>")


def build(d: dict, compact: bool = False) -> str:
    """按 poster 版式把 snapshot() 的结果排成整份 HTML。"""

    css = _CSS
    if compact:
        # 整张卡片等比缩小，不重排
        css = f"#card {{ zoom: {_ZOOM_COMPACT:.5f}; }}\n" + css

    sleep = d["sleep"]
    if sleep["has_struct"]:
        stage_line = (f"浅睡 {sleep['light_text']}h / 深睡 {sleep['deep_text']}h"
                      f" / REM {sleep['rem_text']}h")
        quality_line = f"{sleep['quality_text']} 分 · 夜醒 {sleep['wakes_text']} 次"
    else:
        stage_line = "将在第一次睡眠后记录"
        quality_line = "—"

    gut_col = _col("消化", [
        ("胃内容物", f"{d['gastric_text']} mL · {d['gut_note']}", True),
        ("最近一餐", d["meal"], False),
    ])
    sleep_col = _col("睡眠", [
        ("睡眠时长", f"{sleep['hours_text']} h / 目标 {sleep['goal']:.0f} h", True),
        ("当前阶段", sleep["stage_text"], False),
        ("分期", stage_line, True),
        ("质量", quality_line, True),
    ])

    cols = [gut_col, sleep_col]
    if d["cycle"]:
        c = d["cycle"]
        cols.append(_col("月经周期", [
            ("周期日", f"第 {c['day_text']} 天 · {c['phase_name']}", False),
            ("相位", f"{c['phase_name']} · {c['uterus_name']}", False),
            ("周期长度", f"{c['length_text']} 天", True),
            ("雌激素 / 孕激素",
             f"{c['estrogen_text']} / {c['progesterone_text']}", True),
            ("疼痛", f"{c['pain_text']}/100", True),
        ]))
    cols_style = "" if d["cycle"] else ' style="grid-template-columns:1fr 1fr"'

    health_word_cls = "h-word" if d["health_tone"] != "ok" else "h-word ok"
    flag = f'<div class="flag">{esc(d["flag"])}</div>' if d["flag"] else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head>
<body>
<div id="card">
  <div class="mast">
    <div class="mast-t">麦麦身体</div>
    <div class="mast-s">此刻的生理状态</div>
  </div>
  <div class="r4"></div>
  {flag}
  <div class="kicker">{esc(d['day_no_text'])} · {esc(d['clock_text'])} · {esc(d['ampm'])}</div>
  <div class="timerow">
    <div class="time mono">{esc(d['clock_text'])}</div>
    <div class="tstack">
      <div class="ts"><span class="lab">日期</span><span class="tsv mono">{esc(d['date_line'])}</span></div>
      <div class="ts"><span class="lab">天气</span><span class="tsv">{esc(_weather_text(d['weather']))}</span></div>
    </div>
  </div>

  <div class="r3"></div>
  <div class="health">
    <div class="h-l">
      <div class="lab">健康</div>
      <div class="h-num"><span class="h-big mono">{esc(d['health_text'])}</span><span class="h-of mono">/100</span></div>
      <div class="{health_word_cls}">{esc(d['health_word'])}{_mark(d['health_tone'])}</div>
    </div>
    <div class="h-r">
      <div class="h-row"><span class="k">睡眠债</span><span class="v mono">{esc(d['debt_text'])} h</span>{_mark(d['debt_tone'])}</div>
      <div class="h-row"><span class="k">免疫</span><span class="v">{esc(d['immune_word'])}</span>{_mark(d['immune_tone'])}</div>
      <div class="h-row"><span class="k">疼痛</span><span class="v mono">{esc(d['pain_text'])}</span>{_mark(d['pain_tone'])}</div>
    </div>
  </div>

  <div class="r3"></div>
  <div class="sech"><span class="lab">体征</span><span class="lab">六项 · 实时</span></div>
  <div class="vt">{_vitals_rows(d['vitals'])}</div>

  <div class="r3"></div>
  <div class="sech"><span class="lab">体感</span><span class="lab">0 — 100</span></div>
  <div class="fb">{_feel_rows(d['feels'])}</div>

  <div class="r3"></div>
  <div class="cols"{cols_style}>{''.join(cols)}</div>

  <div class="r1" style="margin-top:10px"></div>
  <div class="foot">
    <span>生理状态为仿真数据，不构成医学建议</span>
    <span class="mono">MAIBOT · BODY</span>
  </div>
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
