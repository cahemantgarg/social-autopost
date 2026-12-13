"""5-slide Instagram carousel renderer (1080x1350, 4:5).

Same design as the slides the Claude task was making: navy background,
orange accent, Poppins font.  Usage:
    python -m autopost.render slides.json out_dir
"""
import html
import json
import os
import pathlib
import re
import sys

from playwright.sync_api import sync_playwright

H = html.escape

CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{width:1080px;height:1350px;font-family:'Poppins','Noto Sans',sans-serif;background:#0B1F3A;color:#fff;overflow:hidden;position:relative}
.bg{position:absolute;inset:0;background:radial-gradient(circle at 88% 8%, rgba(245,166,35,.28) 0, rgba(245,166,35,0) 38%),radial-gradient(circle at 5% 95%, rgba(56,189,248,.20) 0, rgba(56,189,248,0) 40%),linear-gradient(160deg,#0B1F3A 0%,#10294D 55%,#0A1A31 100%)}
.grid{position:absolute;inset:0;background-image:linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px);background-size:54px 54px}
.wrap{position:absolute;inset:0;padding:90px 84px 150px;display:flex;flex-direction:column}
.tag{display:inline-block;align-self:flex-start;background:#F5A623;color:#0B1F3A;font-weight:700;font-size:28px;letter-spacing:2px;padding:12px 26px;border-radius:40px;text-transform:uppercase}
.kicker{color:#F5A623;font-weight:600;font-size:34px;margin-top:40px}
h1{font-size:96px;line-height:1.08;font-weight:800;margin-top:28px;letter-spacing:-1px}
h1 em,h2 em{font-style:normal;color:#F5A623}
h2{font-size:68px;line-height:1.12;font-weight:800;margin-top:26px}
.sub{font-size:41px;line-height:1.5;color:#D6E2F0;margin-top:34px;font-weight:400}
.sub b{color:#fff;font-weight:600}
.badge{margin-top:auto;display:flex;align-items:center;gap:26px;background:rgba(255,255,255,.08);border:2px solid rgba(245,166,35,.65);border-radius:28px;padding:30px 36px}
.badge .ic{width:84px;height:84px;border-radius:20px;background:#F5A623;color:#0B1F3A;display:flex;align-items:center;justify-content:center;font-size:46px;font-weight:800;flex:none}
.badge .t1{font-size:28px;color:#D6E2F0}
.badge .t2{font-size:46px;font-weight:800;color:#fff;line-height:1.1}
.swipe{position:absolute;right:84px;bottom:70px;font-size:30px;font-weight:600;color:#F5A623}
.foot{position:absolute;left:84px;bottom:70px;font-size:28px;color:#9FB3CC;font-weight:500}
.dots{position:absolute;left:0;right:0;bottom:40px;display:flex;justify-content:center;gap:10px}
.dots i{width:12px;height:12px;border-radius:50%;background:rgba(255,255,255,.25)}
.dots i.on{background:#F5A623;width:34px;border-radius:8px}
.card{background:#fff;color:#0B1F3A;border-radius:30px;padding:40px 44px;margin-top:34px;box-shadow:0 18px 40px rgba(0,0,0,.25)}
.card .lab{display:inline-block;font-size:24px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;padding:8px 18px;border-radius:20px;background:#E8EEF7;color:#10294D}
.card .q{font-size:36px;font-weight:600;line-height:1.35;margin-top:18px}
.card .row{display:flex;justify-content:space-between;align-items:flex-end;margin-top:24px;border-top:2px dashed #D3DCE8;padding-top:22px}
.card .lim{font-size:28px;color:#51627A}
.card .lim b{display:block;font-size:40px;color:#0B1F3A}
.card .pay{text-align:right;font-size:28px;color:#51627A}
.card .pay b{display:block;font-size:56px;color:#D9480F;font-weight:800;line-height:1.05}
.card.alt .lab{background:#FFF1DA;color:#A15C00}
.list{margin-top:48px;display:flex;flex-direction:column;gap:30px}
.li{display:flex;gap:26px;align-items:flex-start;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:24px;padding:28px 32px}
.li .n{flex:none;width:64px;height:64px;border-radius:50%;background:#F5A623;color:#0B1F3A;font-weight:800;font-size:34px;display:flex;align-items:center;justify-content:center}
.li .tx{font-size:37px;line-height:1.4;color:#EAF1F9}
.li .tx b{color:#fff}
.qbox{margin-top:46px;background:#F5A623;color:#0B1F3A;border-radius:30px;padding:44px 46px}
.qbox .s{font-size:28px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase}
.qbox .q{font-size:44px;font-weight:700;line-height:1.3;margin-top:14px}
.save{display:flex;gap:22px;margin-top:40px}
.save div{flex:1;text-align:center;background:rgba(255,255,255,.08);border-radius:22px;padding:24px 10px;font-size:30px;font-weight:600}
.chips{display:flex;gap:20px;margin-top:56px}.chip{flex:1;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);border-radius:24px;padding:26px 18px;text-align:center}.chip .e{font-size:58px}.chip .l{font-size:27px;font-weight:600;color:#EAF1F9;margin-top:8px;line-height:1.3}
.src{margin-top:auto;font-size:24px;color:#9FB3CC;line-height:1.5}
"""


def rich(s):
    s = H(s or "")
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)


def _txt(x):
    """Any AI value (str/number/list/dict/None) -> plain string."""
    if x is None:
        return ""
    if isinstance(x, dict):
        return " ".join(_txt(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return " ".join(_txt(v) for v in x)
    return str(x)


def _chip(c):
    """Chip may come as [emoji, label], {"icon"/"emoji": .., "label"/"text": ..}, or "emoji label"."""
    if isinstance(c, dict):
        e = c.get("emoji") or c.get("icon") or c.get("e") or ""
        l = c.get("label") or c.get("text") or c.get("l") or ""
        if not (e or l):
            vals = [_txt(v) for v in c.values()]
            e, l = (vals + ["", ""])[:2]
        return _txt(e), _txt(l)
    if isinstance(c, (list, tuple)):
        vals = [_txt(v) for v in c] + ["", ""]
        return vals[0], vals[1]
    s = _txt(c).strip()
    parts = s.split(" ", 1)
    return (parts[0], parts[1]) if len(parts) == 2 and not parts[0].isalnum() else ("•", s)


class _Slide(dict):
    """Missing keys read as "" so a slightly different AI JSON never crashes rendering."""
    def __missing__(self, key):
        return ""


def _list(x):
    if isinstance(x, list):
        return x
    return [x] if x else []


def _body(sl, i, n, handle):
    sl = _Slide(sl)
    sl["chips"] = [_chip(c) for c in _list(sl.get("chips"))]
    sl["paras"] = [_txt(p) for p in _list(sl.get("paras"))]
    sl["items"] = [_txt(p) for p in _list(sl.get("items"))]
    sl["cards"] = [_Slide(c) if isinstance(c, dict) else _Slide(what=_txt(c)) for c in _list(sl.get("cards"))]
    for k in list(sl):
        if k not in ("chips", "paras", "items", "cards", "type"):
            sl[k] = _txt(sl[k])
    t = sl["type"]
    if t == "cover":
        chips = "".join(
            f'<div class="chip"><div class="e">{H(c[0])}</div><div class="l">{H(c[1])}</div></div>'
            for c in sl.get("chips", []))
        inner = (f'<div class="tag">{H(sl["tag"])}</div><div class="kicker">{H(sl.get("kicker", ""))}</div>'
                 f'<h1>{rich(sl["title"])}</h1><div class="sub">{rich(sl.get("sub", ""))}</div>'
                 f'<div class="chips">{chips}</div><div class="badge"><div class="ic">{H(sl.get("badge_icon", "!"))}</div>'
                 f'<div><div class="t1">{H(sl["badge_small"])}</div><div class="t2">{H(sl["badge_big"])}</div></div></div>')
    elif t == "text":
        inner = (f'<div class="tag">{H(sl["tag"])}</div><h2>{rich(sl["title"])}</h2>'
                 + "".join(f'<div class="sub">{rich(p)}</div>' for p in sl["paras"]))
    elif t == "compare":
        cards = "".join(
            f'<div class="card{" alt" if k % 2 else ""}"><span class="lab">{H(c["label"])}</span>'
            f'<div class="q">{rich(c["what"])}</div><div class="row"><div class="lim">{H(c["limit_small"])}'
            f'<b>{H(c["limit_big"])}</b></div><div class="pay">{H(c["pay_small"])}<b>{H(c["pay_big"])}</b></div></div></div>'
            for k, c in enumerate(sl["cards"]))
        inner = f'<div class="tag">{H(sl["tag"])}</div><h2>{rich(sl["title"])}</h2>{cards}'
    elif t == "checklist":
        items = "".join(
            f'<div class="li"><div class="n">{k + 1}</div><div class="tx">{rich(x)}</div></div>'
            for k, x in enumerate(sl["items"]))
        inner = f'<div class="tag">{H(sl["tag"])}</div><h2>{rich(sl["title"])}</h2><div class="list">{items}</div>'
    elif t == "closing":
        inner = (f'<div class="tag">{H(sl["tag"])}</div><h2>{rich(sl["title"])}</h2>'
                 f'<div class="qbox"><div class="s">{H(sl["q_small"])}</div><div class="q">{rich(sl["question"])}</div></div>'
                 f'<div class="save"><div>🔖 Save</div><div>📤 Share</div><div>💬 Comment</div></div>'
                 f'<div class="src">{rich(sl["source"])}</div>')
    else:
        raise ValueError(f"unknown slide type {t}")
    swipe = '<div class="swipe">Swipe →</div>' if i < n - 1 else ""
    dots = '<div class="dots">' + "".join(f'<i class="{"on" if k == i else ""}"></i>' for k in range(n)) + "</div>"
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f'<div class="bg"></div><div class="grid"></div><div class="wrap">{inner}</div>'
            f'<div class="foot">@{H(handle)}</div>{swipe}{dots}</body></html>')


def render(data, out_dir):
    """Render slides. Returns (list_of_png_paths, list_of_overflowing_slide_numbers)."""
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    slides = data["slides"]
    files, overflow = [], []
    launch = {}
    if os.environ.get("CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["CHROMIUM_PATH"]
    with sync_playwright() as p:
        b = p.chromium.launch(**launch)
        pg = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=1)
        for i, sl in enumerate(slides):
            pg.set_content(_body(sl, i, len(slides), data["handle"]))
            pg.wait_for_timeout(400)
            ov = pg.evaluate("(()=>{const w=document.querySelector('.wrap');return w.scrollHeight>w.clientHeight+2})()")
            f = out / f"slide{i + 1}.png"
            pg.screenshot(path=str(f))
            files.append(f)
            if ov:
                overflow.append(i + 1)
        b.close()
    return files, overflow


if __name__ == "__main__":
    files, ov = render(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2])
    for f in files:
        print(f)
    print("OVERFLOW on slides:", ov if ov else "none")
