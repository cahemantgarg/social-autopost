"""Daily LinkedIn + Instagram auto-post.

    python -m autopost.main generate   # research + write + render slides  -> posts/<date>/
    python -m autopost.main publish    # post to LinkedIn and Instagram, update state/history.json

The GitHub workflow runs `generate`, commits the images (so Instagram can
fetch them from a public URL), then runs `publish`.
"""
import datetime as dt
import json
import os
import pathlib
import re
import sys
from zoneinfo import ZoneInfo

from PIL import Image

from . import llm, news, notify, render
from .safety import redact

ROOT = pathlib.Path(__file__).resolve().parent.parent
HISTORY = ROOT / "state" / "history.json"
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
TODAY = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
DAY_DIR = ROOT / "posts" / TODAY.isoformat()

# ICAI Code of Ethics: words/phrases that must never appear
BANNED = [r"\bbest\b", r"\bleading\b", r"\bexpert", r"\bspecialist", r"\bguarantee", r"contact us",
          r"\bdm\b", r"hire us", r"call now", r"link in bio", r"whatsapp",
          r"\d{10}", r"https?://", r"www\.", r"\.(com|in|net|org|xyz|io|ly|me)\b", r"bit\.ly",
          r"\bpassword", r"\botp\b", r"\bcrypto", r"\bbitcoin", r"\bupi\b", r"\bpaytm\b", r"\bgpay\b",
          r"\blottery", r"\bprize", r"\bgiveaway", r"\binvest(ment)? (scheme|plan)", r"\bdouble your"]


def load_history():
    return json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []


def save_history(h):
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(json.dumps(h, ensure_ascii=False, indent=2), encoding="utf-8")


# Official site names allowed only on a "Source:" line, and never as a link
SOURCE_LINE = re.compile(r"^\s*source\s*:[^\n]*$", re.I)
NO_LINKS = [r"https?://", r"www\.", r"bit\.ly", r"\bt\.me\b", r"wa\.me"]


def _slide_texts(slides):
    out = []
    for sl in slides:
        for k, v in sl.items():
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


def _done(v):
    """True only for a real post (a dry run must not block the real post)."""
    return bool(v) and v != "DRY_RUN"


def build_prompt(history):
    recent = [f"- {h['date']}: {h['topic']}" for h in history[-30:]] or ["- (none yet)"]
    heads = news.headlines() or ["- (headline feed unavailable — search the web yourself)"]
    tpl = (ROOT / "prompts" / "content_prompt.md").read_text(encoding="utf-8")
    return tpl.format(TODAY=TODAY.strftime("%d %B %Y"), WEEKDAY=TODAY.strftime("%A"),
                      HEADLINES="\n".join(heads), RECENT_TOPICS="\n".join(recent), **CONFIG)


def generate():
    history = load_history()
    if any(h["date"] == TODAY.isoformat() and _done(h.get("linkedin")) and _done(h.get("instagram")) for h in history):
        print("Already posted today on both platforms; nothing to do.")
        return
    if (DAY_DIR / "content.json").exists() and any(
            h["date"] == TODAY.isoformat() and (_done(h.get("linkedin")) or _done(h.get("instagram")))
            for h in history):
        # One platform already got today's post: reuse the same content so both match.
        print("Today's post is already out on one platform; reusing the same content for the other.")
        return
    prompt = build_prompt(history)
    content = llm.ask_json(prompt)

    # 1) ethics check, one automatic fix attempt
    bad = ethics_problems(content)
    if bad:
        content = llm.ask_json(prompt + "\n\nYour previous JSON was:\n" + json.dumps(content, ensure_ascii=False)
                               + f"\n\nIt broke the ICAI rules with these words: {bad}. Rewrite without them. Return the full JSON.")
        bad = ethics_problems(content)
        if bad:
            raise SystemExit(f"Ethics check failed even after a rewrite: {bad}. Not posting.")

    # 2) render; if text overflows a slide, ask the AI to shorten it (max 2 times)
    data = {"handle": CONFIG["IG_HANDLE"], "slides": content["slides"]}
    for _ in range(3):
        pngs, overflow = render.render(data, DAY_DIR)
        if not overflow:
            break
        fix = llm.ask_json(
            "These Instagram slides (JSON) overflow on slide numbers " + str(overflow)
            + ". Shorten ONLY the text of those slides (keep meaning, Hinglish, same markup) and return "
              'JSON {"slides": [...all 5 slides...]} only.\n\n' + json.dumps(data["slides"], ensure_ascii=False))
        data["slides"] = content["slides"] = fix["slides"]
    else:
        raise SystemExit(f"Slides still overflow after shortening: {overflow}")

    for p in pngs:  # Instagram API accepts JPEG only
        Image.open(p).convert("RGB").save(p.with_suffix(".jpg"), "JPEG", quality=92)
    (DAY_DIR / "content.json").write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Generated:", content["topic"])


def publish():
    content_file = DAY_DIR / "content.json"
    if not content_file.exists():
        print("No content generated today; nothing to publish.")
        return
    content = json.loads(content_file.read_text(encoding="utf-8"))
    history = load_history()
    entry = next((h for h in history if h["date"] == TODAY.isoformat()), None)
    if entry is None:
        entry = {"date": TODAY.isoformat(), "topic": content["topic"]}
        history.append(entry)

    dry = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
    report, errors = [f"📌 Aaj ka topic: {content['topic']}\n({content.get('why_trending', '')})"], []

    if not _done(entry.get("linkedin")):
        try:
            if dry:
                entry["linkedin"] = "DRY_RUN"
            else:
                from . import linkedin
                entry["linkedin"] = linkedin.post(content["linkedin_post"])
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
    report.append("\n--- LinkedIn post ---\n" + content["linkedin_post"])
    if errors:
        report.append("\n--- Instagram caption (khud post karne ke liye) ---\n" + content["instagram_caption"])
    notify.send("\n".join(report), photo=str(DAY_DIR / "slide1.png"))
    if errors:
        sys.exit(1)  # makes the GitHub run red + GitHub emails you


if __name__ == "__main__":
    {"generate": generate, "publish": publish}[sys.argv[1]]()
