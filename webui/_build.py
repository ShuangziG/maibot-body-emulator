"""把 _style.css + _<page>_body/_extra/_skin_js/_js.html 拼成可直接渲染的 <page>.html。

用法（在插件目录下）：
    python -B webui/_build.py now organs timeline

只改 webui/ 下的碎片文件时需要重跑。

_skin_js.html 是共享皮肤部件：每个页面都拼一份，**放在页面自己的 js 之前**。
顺序是关键 —— 页面 js 一执行就会画曲线，而画布配色的补丁（strokeStyle 旧色 →
皮肤变量）必须在第一笔之前装好；放在后面时首屏曲线会停在旧配色上，只有重绘才救得回来。
它负责向宿主查 [ui] style、给 .lb-root 与 <html> 挂 data-skin / data-theme。
"""
import sys
from pathlib import Path

W = Path(__file__).resolve().parent
css = (W / "_style.css").read_text(encoding="utf-8")
skin_js = W / "_skin_js.html"
skin = skin_js.read_text(encoding="utf-8") if skin_js.exists() else ""


def build(name):
    body_path = W / f"_{name}_body.html"
    js_path = W / f"_{name}_js.html"
    parts = [css]
    if body_path.exists():
        parts.append(body_path.read_text(encoding="utf-8"))
    extra = W / f"_{name}_extra.html"
    if extra.exists():
        parts.append(extra.read_text(encoding="utf-8"))
    if skin:
        parts.append(skin)
    if js_path.exists():
        parts.append(js_path.read_text(encoding="utf-8"))
    out = W / f"{name}.html"
    # 每个碎片自带的尾部换行要先削掉再拼，否则接缝处会多出空行。
    # newline="\n" 是关键：Windows 默认把 \n 翻成 \r\n，会让产物悄悄变大。
    out.write_text("\n".join(x.rstrip("\n") for x in parts) + "\n", encoding="utf-8", newline="\n")
    print(name, len(out.read_text(encoding="utf-8")))


for n in sys.argv[1:]:
    build(n)
