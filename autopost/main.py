"""Daily LinkedIn + Instagram auto-post, with a queue of ready posts for the coming days.

    python -m autopost.main plan [DAYS]   # keep posts ready for today + the next DAYS days (default config QUEUE_DAYS)
    python -m autopost.main generate      # make sure today's post exists (uses the queued one if ready)
    python -m autopost.main publish       # post today's content to LinkedIn and Instagram
    python -m autopost.main rerender      # re-make slides for any post whose content.json was edited by hand
    python -m autopost.main health        # check that the LinkedIn / Instagram / Gemini keys still work

Every command writes its result to state/status.json, which the dashboard (docs/index.html) shows.
Posts live in posts/<YYYY-MM-DD>/ : content.json, slide1..5.jpg, and optionally a file named SKIP
(= no post that day).
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import sys
import traceback
from zoneinfo import ZoneInfo

from . import llm, news, notify
from .safety import redact

ROOT = pathlib.Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts"
HISTORY = ROOT / "state" / "history.json"
STATUS = ROOT / "state" / "status.json"
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
IST = ZoneInfo("Asia/Kolkata")
TODAY = dt.datetime.now(IST).date()

# ICAI Code of Ethics: words/phrases that must never appear
BANNED = [r"\bbest\b", r"\bleading\b", r"\bexpert", r"\bspecialist", r"\bguarantee", r"contact us",
          r"\bdm\b", r"hire us", r"call now", r"link in bio", r"whatsapp",
          r"\d{10}", r"https?://", r"www\.", r"\.(com|in|net|org|xyz|io|ly|me)\b", r"bit\.ly",
          r"\bpassword", r"\botp\b", r"\bcrypto", r"\bbitcoin", r"\bupi\b", r"\bpaytm\b", r"\bgpay\b",
          r"\blottery", r"\bprize", r"\bgiveaway", r"\binvest(ment)? (scheme|plan)", r"\bdouble your"]

# Official site names allowed only on a "Source:" line, and never as a link
SOURCE_LINE = re.compile(r"^\s*source\s*:[^\n]*$", re.I)
NO_LINKS = [r"https?://", r"www\.", r"bit\.ly", r"\bt\.me\b", r"wa\.me"]


# ---------------------------------------------------------------- small helpers
def day_dir(day):
    return POSTS / day.isoformat()


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_history():
    return load_json(HISTORY, [])


def save_history(h):
    write_json(HISTORY, h)


def set_status(key, ok, message, **extra):
    st = load_json(STATUS, {})
    st[key] = {"ok": ok, "time": dt.datetime.now(IST).strftime("%d %b %Y, %I:%M %p"),
               "message": redact(message)[:1500], **extra}
    write_json(STATUS, st)


def _done(v):
    """True only for a real post (a dry run must not block the real post)."""
    return bool(v) and v != "DRY_RUN"


def is_skipped(day):
    return (day_dir(day) / "SKIP").exists()


def load_content(day):
    f = day_dir(day) / "content.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def slides_hash(content):
    raw = json.dumps({"s": content.get("slides"), "h": CONFIG["IG_HANDLE"]}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def slides_ready(day, content):
    d = day_dir(day)
    n = len(content.get("slides", []))
    return ((d / ".slides_hash").exists() and (d / ".slides_hash").read_text().strip() == slides_hash(content)
            and all((d / f"slide{i}.jpg").exists() for i in range(1, n + 1)))


def queued_topics(exclude_day=None):
    out = []
    if POSTS.exists():
        for d in sorted(POSTS.iterdir()):
            if d.is_dir() and d.name != exclude_day and (d / "content.json").exists():
                try:
                    out.append((d.name, json.loads((d / "content.json").read_text(encoding="utf-8"))["topic"]))
                except Exception:
                    pass
    return out


# ---------------------------------------------------------------- checks
def _slide_texts(slides):
    out = []
    for sl in slides:
        if not isinstance(sl, dict):
            out.append(str(sl))
            continue
        for v in sl.values():
            if isinstance(v, str):
                out.append(v)
            elif isinstance(v, list):
                for x in v:
                    if isinstance(x, str):
                        out.append(x)
                    elif isinstance(x, list):
                        out += [str(y) for y in x]
                    elif isinstance(x, dict):
                        out += [str(y) for y in x.values()]
    return "\n".join(out)


def ethics_problems(content):
    texts = [content.get("linkedin_post", ""), content.get("instagram_caption", ""), _slide_texts(content.get("slides", []))]
    found = set()
    for t in texts:
        for pat in NO_LINKS:  # links are never allowed anywhere, not even on the Source line
            m = re.search(pat, t, re.I)
            if m:
                found.add(m.group(0))
        # site names like gst.gov.in are allowed only on a line that starts with "Source:"
        body = "\n".join(l for l in t.splitlines() if not SOURCE_LINE.match(l))
        for pat in BANNED:
            m = re.search(pat, body, re.I)
            if m:
                found.add(m.group(0))
        for m in re.findall(r"@([A-Za-z0-9_.]+)", t):  # only our own handle may be @-mentioned
            if m.lower().rstrip(".") != CONFIG["IG_HANDLE"].lower():
                found.add("@" + m)
    if not 300 <= len(content.get("linkedin_post", "")) <= 3000:
        found.add("linkedin length")
    if not 300 <= len(content.get("instagram_caption", "")) <= 2200:
        found.add("caption length")
    if len(content.get("slides", [])) != 5:
        found.add("slides != 5")
    return sorted(found)


_STOP = set("the a an and or of for to in on with from by is are ke ki ka ko se me mein aur kya hai fy gst".split())


def _words(t):
    return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in _STOP and len(w) > 1}


def similar_topic(topic, others):
    """Return the earlier topic that is too close to `topic` (word overlap), else None."""
    a = _words(topic)
    for o in others:
        b = _words(o)
        if a and b and len(a & b) / min(len(a), len(b)) >= 0.6:
            return o
    return None


# ---------------------------------------------------------------- writing a post
_HEADLINES = None


def build_prompt(day, avoid):
    global _HEADLINES
    if _HEADLINES is None:
        _HEADLINES = news.headlines() or ["- (headline feed unavailable — search the web yourself)"]
    recent = [f"- {d}: {t}" for d, t in avoid] or ["- (none yet)"]
    if day == TODAY:
        note = ""
    else:
        note = (f"\nIMPORTANT: this post is prepared in advance. Today is really {TODAY.strftime('%d %B %Y')}, "
                f"but it will be PUBLISHED on {day.strftime('%d %B %Y')} ({(day - TODAY).days} days later). "
                "Write it so that it is still correct and useful on the publish date: do not pick a deadline that "
                "falls before the publish date, and do not say 'aaj'/'kal' about news from today. "
                "Prefer evergreen explainers or upcoming deadlines after the publish date.\n")
    tpl = (ROOT / "prompts" / "content_prompt.md").read_text(encoding="utf-8")
    return tpl.format(TODAY=day.strftime("%d %B %Y"), WEEKDAY=day.strftime("%A"), PLAN_NOTE=note,
                      HEADLINES="\n".join(_HEADLINES), RECENT_TOPICS="\n".join(recent), **CONFIG)


def _avoid_list(day):
    hist = [(h["date"], h["topic"]) for h in load_history()[-30:]]
    q = queued_topics(exclude_day=day.isoformat())
    seen = {d for d, _ in hist}
    return hist + [(d, t) for d, t in q if d not in seen]


def write_post(day):
    """Ask the AI for one day's post, check it, render slides. Saves posts/<day>/."""
    avoid = _avoid_list(day)
    prompt = build_prompt(day, avoid)
    content = llm.ask_json(prompt)

    # 1) never repeat a recent / already-planned topic (one retry)
    dup = similar_topic(content.get("topic", ""), [t for _, t in avoid])
    if dup:
        content = llm.ask_json(prompt + f"\n\nYour topic \"{content.get('topic')}\" is too close to the earlier topic "
                               f"\"{dup}\". Choose a clearly DIFFERENT subject. Return the full JSON.")
        dup = similar_topic(content.get("topic", ""), [t for _, t in avoid])
        if dup:
            raise RuntimeError(f"AI kept repeating the topic \"{dup}\"")

    # 2) ethics check, one automatic fix attempt
    bad = ethics_problems(content)
    if bad:
        content = llm.ask_json(prompt + "\n\nYour previous JSON was:\n" + json.dumps(content, ensure_ascii=False)
                               + f"\n\nIt broke the ICAI rules with these words: {bad}. Rewrite without them. Return the full JSON.")
        bad = ethics_problems(content)
        if bad:
            raise RuntimeError(f"Ethics check failed even after a rewrite: {bad}. Not using this post.")

    # 3) render; if text overflows a slide, ask the AI to shorten it (max 2 times)
    for _ in range(3):
        overflow = render_day(day, content)
        if not overflow:
            break
        fix = llm.ask_json(
            "These Instagram slides (JSON) overflow on slide numbers " + str(overflow)
            + ". Shorten ONLY the text of those slides (keep meaning, Hinglish, same markup) and return "
              'JSON {"slides": [...all 5 slides...]} only.\n\n' + json.dumps(content["slides"], ensure_ascii=False))
        content["slides"] = fix["slides"]
    else:
        raise RuntimeError(f"Slides still overflow after shortening: {overflow}")

    content["prepared_on"] = TODAY.isoformat()
    write_json(day_dir(day) / "content.json", content)
    (day_dir(day) / ".slides_hash").write_text(slides_hash(content))
    print(f"Ready {day}: {content['topic']}")
    return content


def render_day(day, content):
    """Render the 5 slides to posts/<day>/slideN.jpg. Returns the overflowing slide numbers."""
    from PIL import Image
    from . import render
    d = day_dir(day)
    pngs, overflow = render.render({"handle": CONFIG["IG_HANDLE"], "slides": content["slides"]}, d)
    for p in pngs:  # Instagram API accepts JPEG only; PNGs are not kept
        Image.open(p).convert("RGB").save(p.with_suffix(".jpg"), "JPEG", quality=92)
        p.unlink()
    return overflow


# ---------------------------------------------------------------- commands
def plan(days=None):
    """Keep a post ready for today and each of the next `days` days."""
    days = int(days or os.environ.get("QUEUE_DAYS") or CONFIG.get("QUEUE_DAYS", 7))
    days = max(1, min(days, 14))
    posted = {h["date"] for h in load_history() if _done(h.get("linkedin")) or _done(h.get("instagram"))}
    made, failed = [], []
    for k in range(0, days + 1):
        day = TODAY + dt.timedelta(days=k)
        if day.isoformat() in posted or is_skipped(day) or load_content(day):
            continue
        try:
            made.append(f"{day.strftime('%d %b')}: {write_post(day)['topic']}")
        except Exception as e:
            failed.append(f"{day.strftime('%d %b')}: {redact(e)}")
            print("Plan failed for", day, ":", redact(e))
            if len(failed) >= 2:  # AI is down / out of quota: stop, try again next run
                break
    if made:
        msg = "Nayi posts taiyaar: " + "; ".join(made)
    elif failed:
        msg = "Koi nayi post nahi ban payi."
    else:
        msg = "Queue pehle se poori thi, kuch naya nahi banana pada."
    if failed:
        msg += " | Nahi ban payi: " + "; ".join(failed)
    set_status("plan", bool(made) or not failed, msg)  # partial success is fine: next run fills the gap
    if failed and not made:
        raise SystemExit(msg)


def generate():
    """Make sure today's post exists (queued post is used as is)."""
    if is_skipped(TODAY):
        print("Aaj SKIP hai; koi post nahi.")
        return
    content = load_content(TODAY)
    if content:
        if not slides_ready(TODAY, content):  # edited by hand, or slides missing
            overflow = render_day(TODAY, content)
            (day_dir(TODAY) / ".slides_hash").write_text(slides_hash(content))
            if overflow:
                print("Warning: text overflows on slides", overflow)
        print("Using the ready post:", content["topic"])
        return
    write_post(TODAY)


def rerender():
    """Re-make slides for today/future posts whose content.json changed (hand edits)."""
    done, warn = [], []
    for d in sorted(POSTS.iterdir()) if POSTS.exists() else []:
        try:
            day = dt.date.fromisoformat(d.name)
        except ValueError:
            continue
        if day < TODAY:
            continue
        content = load_content(day)
        if not content or slides_ready(day, content):
            continue
        try:
            overflow = render_day(day, content)
            (d / ".slides_hash").write_text(slides_hash(content))
            done.append(day.strftime("%d %b"))
            if overflow:
                warn.append(f"{day.strftime('%d %b')} slide {overflow} mein text bahar ja raha hai, chhota karein")
            bad = ethics_problems(content)
            if bad:
                warn.append(f"{day.strftime('%d %b')}: in shabdon par dhyan dein {bad}")
        except Exception as e:
            warn.append(f"{day.strftime('%d %b')}: {redact(e)}")
    if done or warn:
        set_status("edit", not warn, ("Slides dobara bani: " + ", ".join(done) if done else "")
                   + (" | Dhyan dein: " + "; ".join(warn) if warn else ""))


def publish():
    if is_skipped(TODAY):
        set_status("publish", True, f"{TODAY.strftime('%d %b')}: SKIP tha, post nahi ki.")
        return
    content = load_content(TODAY)
    if not content:
        raise RuntimeError("Aaj ki post bani hi nahi (content.json missing).")
    history = load_history()
    entry = next((h for h in history if h["date"] == TODAY.isoformat()), None)
    if entry is None:
        entry = {"date": TODAY.isoformat(), "topic": content["topic"]}
        history.append(entry)
    entry["topic"] = content["topic"]

    dry = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
    report, errors = [f"📌 Aaj ka topic: {content['topic']}"], []

    if not _done(entry.get("linkedin")):
        try:
            if dry:
                entry["linkedin"] = "DRY_RUN"
            else:
                from . import linkedin
                slides = [day_dir(TODAY) / f"slide{i}.jpg" for i in range(1, len(content["slides"]) + 1)]
                entry["linkedin"] = linkedin.post(content["linkedin_post"], slides, content["topic"])
            report.append(f"✅ LinkedIn: {entry['linkedin']}")
        except Exception as e:
            errors.append(redact(f"❌ LinkedIn fail: {e}"))

    if not _done(entry.get("instagram")):
        try:
            repo = os.environ["GITHUB_REPOSITORY"]
            branch = os.environ.get("GITHUB_REF_NAME", "main")
            urls = [f"https://raw.githubusercontent.com/{repo}/{branch}/posts/{TODAY.isoformat()}/slide{i}.jpg"
                    for i in range(1, len(content["slides"]) + 1)]
            if dry:
                entry["instagram"] = "DRY_RUN"
            else:
                from . import instagram
                entry["instagram"] = instagram.post_carousel(urls, content["instagram_caption"])
            report.append(f"✅ Instagram: {entry['instagram']}")
        except Exception as e:
            errors.append(redact(f"❌ Instagram fail: {e}"))

    if not dry:  # a dry run never marks the day as posted
        save_history(history)
    report += errors
    notify.send("\n".join(report))
    if errors:
        raise RuntimeError(" | ".join(errors))
    set_status("publish", True, " | ".join(report))


def health():
    """Check each connection; results shown on the dashboard. Never fails the run."""
    import requests
    res = {}
    tok = os.environ.get("LINKEDIN_ACCESS_TOKEN")
    if tok:
        try:
            r = requests.get("https://api.linkedin.com/v2/userinfo", headers={"Authorization": f"Bearer {tok}"}, timeout=30)
            res["linkedin"] = {"ok": r.status_code == 200,
                               "message": "Chal raha hai" if r.status_code == 200 else f"Token kaam nahi kar raha (HTTP {r.status_code}) — naya token banana hoga"}
        except Exception as e:
            res["linkedin"] = {"ok": False, "message": redact(f"Check nahi ho paya: {e}")}
    else:
        res["linkedin"] = {"ok": False, "message": "LINKEDIN_ACCESS_TOKEN secret nahi mila"}
    since = CONFIG.get("LINKEDIN_TOKEN_SET_ON")
    if since:
        exp = dt.date.fromisoformat(since) + dt.timedelta(days=60)
        res["linkedin"]["expires"] = exp.isoformat()
        left = (exp - TODAY).days
        if left <= 10:
            res["linkedin"]["ok"] = res["linkedin"]["ok"] and left > 0
            res["linkedin"]["message"] += f" | Token {exp.strftime('%d %b %Y')} ko khatam hoga ({left} din) — naya bana lein"

    tok = os.environ.get("IG_ACCESS_TOKEN")
    if tok:
        try:
            from . import instagram
            uid = instagram._ig_user_id()
            info = instagram._call("GET", uid, fields="username")
            msg = f"Chal raha hai (@{info.get('username', '?')})"
            try:
                dbg = instagram._call("GET", "debug_token", input_token=tok).get("data", {})
                exp = dbg.get("expires_at") or 0
                if exp:
                    exp_d = dt.datetime.fromtimestamp(exp, IST).date()
                    msg += f" | token {exp_d.strftime('%d %b %Y')} ko khatam hoga"
                    res["instagram"] = {"ok": (exp_d - TODAY).days > 7, "message": msg, "expires": exp_d.isoformat()}
                else:
                    msg += " | token kabhi expire nahi hoga"
            except Exception:
                pass
            res.setdefault("instagram", {"ok": True, "message": msg})
        except Exception as e:
            res["instagram"] = {"ok": False, "message": redact(f"Instagram connection mein dikkat: {e}")}
    else:
        res["instagram"] = {"ok": False, "message": "IG_ACCESS_TOKEN secret nahi mila"}

    key = os.environ.get("GEMINI_API_KEY")
    if key:
        model = llm._gemini_models()[0]
        try:
            r = requests.get(f"https://generativelanguage.googleapis.com/v1beta/models/{model}",
                             headers={"x-goog-api-key": key}, timeout=30)
            res["gemini"] = {"ok": r.status_code == 200,
                             "message": f"Model {model}: " + ("chal raha hai" if r.status_code == 200 else f"HTTP {r.status_code}")}
        except Exception as e:
            res["gemini"] = {"ok": False, "message": redact(f"Check nahi ho paya: {e}")}
    else:
        res["gemini"] = {"ok": False, "message": "GEMINI_API_KEY secret nahi mila"}
    st = load_json(STATUS, {})
    st["health"] = {**res, "time": dt.datetime.now(IST).strftime("%d %b %Y, %I:%M %p")}
    write_json(STATUS, st)
    print(json.dumps(res, ensure_ascii=False, indent=1))


COMMANDS = {"plan": plan, "generate": generate, "publish": publish, "rerender": rerender, "health": health}

if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    try:
        COMMANDS[cmd](*args)
    except SystemExit as e:
        if cmd in ("generate", "publish") and e.code not in (0, None):
            set_status("publish", False, f"{TODAY.strftime('%d %b')}: {e}")
        raise
    except Exception as e:
        traceback.print_exc()
        if cmd in ("generate", "publish"):
            set_status("publish", False, f"{TODAY.strftime('%d %b')} ki post nahi gayi ({cmd}): {redact(e)}")
        else:
            set_status(cmd, False, redact(e))
        sys.exit(1)
