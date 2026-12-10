"""AI provider (no Claude needed).

Default: Google Gemini with Google Search grounding (free tier is enough
for one post a day).  Optional: OpenAI with web search.
Choose with env AI_PROVIDER = gemini | openai.
"""
import json
import os
import re
import time

import requests

from .safety import redact


def _gemini_models():
    """Main model first, then backups (GEMINI_FALLBACKS, comma separated) used
    when the main model is overloaded (503), over quota (429) or retired (404)."""
    main = os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash"
    extra = os.environ.get("GEMINI_FALLBACKS") or "gemini-3.5-flash-lite"
    models = [main] + [m.strip() for m in extra.split(",") if m.strip()]
    return list(dict.fromkeys(models))


def _gemini(prompt: str) -> str:
    last = None
    for model in _gemini_models():
        try:
            return _gemini_one(prompt, model)
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            if code not in (404, 429, 500, 503):
                raise
            print(f"Gemini: {model} gave HTTP {code}, trying the next model.")
            last = e
    raise last


def _gemini_one(prompt: str, model: str) -> str:
    key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.6},
    }
    # Google Search grounding: GEMINI_SEARCH = auto (default) | on | off.
    # Free-tier keys get 0 grounding quota on Gemini 3+ models (HTTP 429), so in
    # "auto" mode we retry the same request without search; the prompt already
    # contains today's Google News headlines.
    mode = os.environ.get("GEMINI_SEARCH", "auto").lower()
    if mode != "off":
        body["tools"] = [{"google_search": {}}]
    r = requests.post(url, headers={"x-goog-api-key": key}, json=body, timeout=300)
    if r.status_code == 429 and mode == "auto":
        print("Gemini: search grounding not available on this key, retrying without search.")
        body.pop("tools", None)
        r = requests.post(url, headers={"x-goog-api-key": key}, json=body, timeout=300)
    r.raise_for_status()
    data = r.json()
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def _openai(prompt: str) -> str:
    key = os.environ["OPENAI_API_KEY"]
    model = os.environ.get("OPENAI_MODEL", "gpt-4.1")
    r = requests.post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": model, "tools": [{"type": "web_search"}], "input": prompt},
        timeout=300,
    )
    r.raise_for_status()
    out = []
    for item in r.json().get("output", []):
        if item.get("type") == "message":
            for c in item.get("content", []):
                if c.get("type") == "output_text":
                    out.append(c["text"])
    return "".join(out)


def ask(prompt: str) -> str:
    provider = os.environ.get("AI_PROVIDER", "gemini").lower()
    fn = {"gemini": _gemini, "openai": _openai}[provider]
    last = None
    for attempt in range(3):
        try:
            return fn(prompt)
        except Exception as e:  # network hiccup / rate limit
            last = e
            time.sleep(20 * (attempt + 1))
    raise RuntimeError(redact(f"AI call failed: {last}"))


def ask_json(prompt: str) -> dict:
    """Ask and parse the JSON object in the reply (tolerates ```json fences)."""
    for _ in range(2):
        text = ask(prompt)
        m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S) or re.search(r"(\{.*\})", text, re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
        prompt += "\n\nIMPORTANT: Your last reply was not valid JSON. Reply with ONE valid JSON object only."
    raise ValueError("AI did not return valid JSON:\n" + redact(text[:2000]))
