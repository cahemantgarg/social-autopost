"""Cheap check (standard library only) run before installing anything:
does today still need posting, and is the queue running low?
Writes post=true/false and plan=true/false to $GITHUB_OUTPUT."""
import datetime as dt
import json
import os
import pathlib
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
today = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
try:
    hist = json.loads((ROOT / "state" / "history.json").read_text(encoding="utf-8"))
except FileNotFoundError:
    hist = []


def done(v):
    return bool(v) and v != "DRY_RUN"


entry = next((h for h in hist if h.get("date") == today.isoformat()), {})
skipped = (ROOT / "posts" / today.isoformat() / "SKIP").exists()
post = not skipped and not (done(entry.get("linkedin")) and done(entry.get("instagram")))
if os.environ.get("FORCE") == "true":
    post = not skipped

days = int(os.environ.get("QUEUE_DAYS") or cfg.get("QUEUE_DAYS", 7))
ready = 0
for k in range(1, days + 1):
    d = ROOT / "posts" / (today + dt.timedelta(days=k)).isoformat()
    if (d / "content.json").exists() or (d / "SKIP").exists():
        ready += 1
plan = ready < days

print(f"today={today} post_needed={post} skipped={skipped} queue={ready}/{days}")
with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
    f.write(f"post={'true' if post else 'false'}\nplan={'true' if plan else 'false'}\n")
