"""Optional: send yourself a Telegram message (and the cover image) after each run.
Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID; if not set, this does nothing."""
import os

import requests

from .safety import redact


def send(text, photo=None):
    text = redact(text)
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print("[notify]", text)
        return
    base = f"https://api.telegram.org/bot{tok}"
    try:
        for i in range(0, len(text), 3900):
            requests.post(f"{base}/sendMessage", data={"chat_id": chat, "text": text[i:i + 3900]}, timeout=30)
        if photo and os.path.exists(photo):
            with open(photo, "rb") as f:
                requests.post(f"{base}/sendPhoto", data={"chat_id": chat}, files={"photo": f}, timeout=60)
    except Exception as e:
        print("[notify] failed:", redact(e))
