"""Build docs/index.html — the post calendar shown on GitHub Pages.

    python -m autopost.dashboard

It is a plain static page (no login, no keys inside). Every button opens the
matching GitHub page (run a workflow, edit / skip / delete a post), so changes
are always made by you, signed in to GitHub.
"""
import datetime as dt
import html
import json
import os
import urllib.parse

from .main import CONFIG, POSTS, ROOT, STATUS, TODAY, _done, load_content, load_history, load_json, slides_hash

H = html.escape
REPO = os.environ.get("GITHUB_REPOSITORY", "cahemantgarg/social-autopost")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
GH = f"https://github.com/{REPO}"
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}"
DAYS = ["Somvar", "Mangalvar", "Budhvar", "Guruvar", "Shukravar", "Shanivar", "Ravivar"]

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;background:#F3F6FA;color:#14233A}
header{background:#0B1F3A;color:#fff;padding:22px 18px 18px}header h1{margin:0;font-size:22px}header p{margin:6px 0 0;color:#C9D6E6;font-size:14px}
main{max-width:980px;margin:0 auto;padding:16px}
.btns{display:flex;flex-wrap:wrap;gap:10px;margin:4px 0 18px}
a.b{display:inline-block;text-decoration:none;border-radius:10px;padding:10px 14px;font-weight:600;font-size:14px;background:#fff;color:#0B1F3A;border:1px solid #C9D6E6}
a.b.p{background:#F5A623;border-color:#F5A623;color:#0B1F3A}a.b.s{padding:6px 10px;font-size:13px}a.b.r{color:#B42318;border-color:#F1C4BF}
.panel{background:#fff;border-radius:14px;padding:14px 16px;margin-bottom:14px;box-shadow:0 1px 3px rgba(11,31,58,.08)}
.panel h2{font-size:16px;margin:0 0 10px}
.st{display:flex;gap:8px;align-items:flex-start;font-size:14px;margin:6px 0}.st .d{flex:none;width:10px;height:10px;border-radius:50%;margin-top:5px}
.ok .d{background:#12B76A}.bad .d{background:#F04438}.st small{color:#667085}
.day{background:#fff;border-radius:14px;padding:14px 16px;margin-bottom:14px;box-shadow:0 1px 3px rgba(11,31,58,.08);border-left:5px solid #C9D6E6}
.day.q{border-left-color:#F5A623}.day.done{border-left-color:#12B76A}.day.skip{border-left-color:#98A2B3;opacity:.8}.day.miss{border-left-color:#F04438}
.dh{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center}.dh b{font-size:16px}
.tag{font-size:12px;font-weight:700;padding:4px 9px;border-radius:20px;background:#EEF2F6}
.q .tag{background:#FFF1DA;color:#A15C00}.done .tag{background:#D1FADF;color:#05603A}.miss .tag{background:#FEE4E2;color:#B42318}
.topic{font-size:17px;font-weight:700;margin:8px 0}
.thumbs{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px}.thumbs img{height:150px;border-radius:8px;border:1px solid #E4E7EC}
details{margin-top:8px;font-size:14px}summary{cursor:pointer;color:#344054;font-weight:600}
pre{white-space:pre-wrap;font-family:inherit;background:#F8FAFC;border-radius:8px;padding:10px;margin:8px 0 0}
.acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.help li{margin:6px 0;font-size:14px;line-height:1.5}.muted{color:#667085;font-size:13px}
table{border-collapse:collapse;width:100%;font-size:14px}td{padding:6px 4px;border-top:1px solid #EEF2F6;vertical-align:top}
"""


def _status_line(label, s):
    if not s:
        return ""
    cls = "ok" if s.get("ok") else "bad"
    msg = s.get("message", "")
    if s.get("expires") and "khatam" not in msg:
        msg += f" | token {dt.date.fromisoformat(s['expires']).strftime('%d %b %Y')} tak chalega"
    return (f'<div class="st {cls}"><span class="d"></span><div><b>{H(label)}:</b> {H(msg)}'
            f'{" <small>(" + H(s["time"]) + ")</small>" if s.get("time") else ""}</div></div>')


def _day_card(day, content, entry, kind):
    iso = day.isoformat()
    path = f"posts/{iso}"
    title = f"{day.strftime('%d %b %Y')} · {DAYS[day.weekday()]}" + (" (aaj)" if day == TODAY else "")
    badge = {"q": "🕒 Ready, 10:37 AM par jayegi", "done": "✅ Post ho gayi", "skip": "⏸ Skip — is din post nahi",
             "miss": "❌ Post nahi gayi", "empty": "➕ Abhi bani nahi"}[kind]
    out = [f'<div class="day {kind}"><div class="dh"><b>{H(title)}</b><span class="tag">{badge}</span></div>']
    if content:
        out.append(f'<div class="topic">{H(content.get("topic", ""))}</div>')
        v = slides_hash(content)
        imgs = "".join(f'<a href="{RAW}/{path}/slide{i}.jpg?v={v}" target="_blank" rel="noopener">'
                       f'<img loading="lazy" src="{RAW}/{path}/slide{i}.jpg?v={v}" alt="slide {i}"></a>'
                       for i in range(1, len(content.get("slides", [])) + 1))
        out.append(f'<div class="thumbs">{imgs}</div>')
        out.append(f'<details><summary>LinkedIn post padhein</summary><pre>{H(content.get("linkedin_post", ""))}</pre></details>')
        out.append(f'<details><summary>Instagram caption padhein</summary><pre>{H(content.get("instagram_caption", ""))}</pre></details>')
    if entry:
        links = []
        if _done(entry.get("linkedin")):
            links.append(f'<a class="b s" href="{H(entry["linkedin"])}" target="_blank" rel="noopener">LinkedIn par dekhein</a>')
        if _done(entry.get("instagram")):
            links.append(f'<a class="b s" href="{H(entry["instagram"])}" target="_blank" rel="noopener">Instagram par dekhein</a>')
        if links:
            out.append('<div class="acts">' + "".join(links) + "</div>")
    if kind in ("q", "skip", "empty") and day >= TODAY:
        acts = []
        if content and kind == "q":
            acts.append(f'<a class="b s" href="{GH}/edit/{BRANCH}/{path}/content.json" target="_blank" rel="noopener">✏️ Text badlein</a>')
            acts.append(f'<a class="b s r" href="{GH}/delete/{BRANCH}/{path}/content.json" target="_blank" rel="noopener">🔄 Hatao, naya topic banwao</a>')
        if kind == "skip":
            acts.append(f'<a class="b s" href="{GH}/delete/{BRANCH}/{path}/SKIP" target="_blank" rel="noopener">▶️ Skip hatao (post jaye)</a>')
        else:
            q = urllib.parse.urlencode({"filename": "SKIP", "value": "Is din post nahi karni.\n"})
            acts.append(f'<a class="b s" href="{GH}/new/{BRANCH}/{path}?{q}" target="_blank" rel="noopener">⏸ Is din skip karo</a>')
        out.append('<div class="acts">' + "".join(acts) + "</div>")
    out.append("</div>")
    return "".join(out)


def build():
    st = load_json(STATUS, {})
    hist = {h["date"]: h for h in load_history()}
    queue_days = int(os.environ.get("QUEUE_DAYS") or CONFIG.get("QUEUE_DAYS", 7))

    # upcoming: today .. last planned day (at least today + queue_days)
    future = []
    last = TODAY + dt.timedelta(days=queue_days)
    if POSTS.exists():
        for d in POSTS.iterdir():
            try:
                last = max(last, dt.date.fromisoformat(d.name))
            except ValueError:
                pass
    day = TODAY
    while day <= last:
        iso = day.isoformat()
        content, entry = load_content(day), hist.get(iso)
        if entry and (_done(entry.get("linkedin")) and _done(entry.get("instagram"))):
            kind = "done"
        elif (POSTS / iso / "SKIP").exists():
            kind = "skip"
        elif content:
            kind = "q"
        else:
            kind = "empty"
        future.append(_day_card(day, content, entry, kind))
        day += dt.timedelta(days=1)

    past = []
    for k in range(1, 15):
        day = TODAY - dt.timedelta(days=k)
        entry = hist.get(day.isoformat())
        if not entry and not (POSTS / day.isoformat()).exists():
            continue
        content = load_content(day)
        if entry and _done(entry.get("linkedin")) and _done(entry.get("instagram")):
            kind = "done"
        elif (POSTS / day.isoformat() / "SKIP").exists():
            kind = "skip"
        else:
            kind = "miss"
        if entry and kind == "miss" and (_done(entry.get("linkedin")) or _done(entry.get("instagram"))):
            kind = "done"
        past.append(_day_card(day, content, entry, kind))

    ready = sum(1 for k in range(0, queue_days + 1)
                if load_content(TODAY + dt.timedelta(days=k)) or (POSTS / (TODAY + dt.timedelta(days=k)).isoformat() / "SKIP").exists())
    hl = st.get("health", {})
    health = "".join(_status_line(n, hl.get(k)) for k, n in (("linkedin", "LinkedIn"), ("instagram", "Instagram"), ("gemini", "Gemini AI")))
    runs = "".join(_status_line(n, st.get(k)) for k, n in (("publish", "Aakhri posting"), ("plan", "Advance posts"), ("edit", "Aapke edits")))
    updated = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %I:%M %p")

    page = f"""<!doctype html><html lang="hi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Post Planner · {H(CONFIG['FIRM'])}</title><style>{CSS}</style></head><body>
<header><h1>📅 Social Post Planner</h1><p>{H(CONFIG['PERSON'])} · LinkedIn + Instagram @{H(CONFIG['IG_HANDLE'])} · roz 10:37 AM</p></header>
<main>
<div class="btns">
 <a class="b p" href="{GH}/actions/workflows/manage-posts.yml" target="_blank" rel="noopener">➕ Aage ki posts banao</a>
 <a class="b" href="{GH}/actions/workflows/daily-post.yml" target="_blank" rel="noopener">🚀 Aaj ki post abhi bhejo</a>
 <a class="b" href="{GH}/actions" target="_blank" rel="noopener">📜 Saare runs</a>
</div>
<div class="panel"><h2>Abhi ki halat — agle {queue_days + 1} din mein se {ready} din ki post taiyaar</h2>{runs or '<div class="muted">Abhi koi run nahi hua.</div>'}</div>
<div class="panel"><h2>Connections</h2>{health or '<div class="muted">Pehli check agle run mein hogi.</div>'}</div>
<h2 style="font-size:18px">Aane wali posts</h2>
{''.join(future)}
<h2 style="font-size:18px">Pichhle 14 din</h2>
{''.join(past) or '<div class="muted">Kuch nahi.</div>'}
<div class="panel help"><h2>Kaise use karein</h2><ul>
<li><b>Aage ki posts:</b> ye apne aap hamesha {queue_days} din aage tak bani rehti hain (roz posting ke baad queue bhar jaati hai). Turant chahiye to “➕ Aage ki posts banao” → <i>Run workflow</i> → din ki ginti → hara <i>Run workflow</i> button.</li>
<li><b>Text badalna:</b> “✏️ Text badlein” → GitHub editor khulega. Sirf “ ” ke andar ka text badlein, quotes aur commas mat hatayein (<code>\\n</code> = nayi line). Neeche <i>Commit changes</i> dabayein. 2–3 minute mein slides dobara ban jayengi aur yeh page update ho jayega.</li>
<li><b>Topic pasand nahi:</b> “🔄 Hatao, naya topic banwao” → <i>Commit changes</i>. Agle run mein us din ke liye nayi post ban jayegi.</li>
<li><b>Kisi din post nahi chahiye:</b> “⏸ Is din skip karo” → <i>Commit new file</i>. Wapas chalu karne ke liye “▶️ Skip hatao”.</li>
<li><b>Fail ho jaye to:</b> 10:37 ke baad 1:07 PM aur 6:07 PM par apne aap dobara koshish hoti hai. Teeno baar fail ho to GitHub aapko email karta hai, aur upar “Aakhri posting” mein wajah likhi hogi.</li>
<li><b>LinkedIn token</b> 60 din chalta hai. Connections mein khatam hone ki date dikhegi; 10 din pehle laal ho jayega. Naya token LinkedIn Developer → Daily Autopost app → Auth → Token generator se banakar GitHub Settings → Secrets → <code>LINKEDIN_ACCESS_TOKEN</code> mein update karein, aur <code>config.json</code> mein <code>LINKEDIN_TOKEN_SET_ON</code> ki date badal dein.</li>
</ul><p class="muted">Page update: {H(updated)}. Yeh page har run ke baad apne aap banta hai; isme koi password/token nahi hai.</p></div>
</main></body></html>"""
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    (ROOT / "docs" / ".nojekyll").write_text("")
    print("Dashboard written:", out)


if __name__ == "__main__":
    build()
