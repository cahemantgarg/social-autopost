"""Security helpers."""
import os

SECRET_VARS = ["GEMINI_API_KEY", "OPENAI_API_KEY", "LINKEDIN_ACCESS_TOKEN", "IG_ACCESS_TOKEN",
               "TELEGRAM_BOT_TOKEN"]


def redact(text) -> str:
    """Remove every secret value from text before it is logged or sent anywhere."""
    text = str(text)
    for v in SECRET_VARS:
        val = os.environ.get(v)
        if val and len(val) > 6:
            text = text.replace(val, "***")
    return text
