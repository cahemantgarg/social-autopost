"""Publish a text post on your personal LinkedIn profile via the official API.

Needs: LINKEDIN_ACCESS_TOKEN (scopes: openid profile w_member_social).
The token lasts 60 days — run tools/get_linkedin_token.py again to renew it.
"""
import datetime as dt
import os
import re

import requests

from .safety import redact


def _version():
    # LinkedIn wants a YYYYMM API version that is still supported; 2 months back is safe.
    if os.environ.get("LINKEDIN_VERSION"):
        return os.environ["LINKEDIN_VERSION"]
    d = dt.date.today().replace(day=1) - dt.timedelta(days=40)
    return d.strftime("%Y%m")


def _little_text(text: str) -> str:
    """LinkedIn 'commentary' uses 'little text' format: reserved chars must be escaped,
    hashtags become {hashtag|\\#|Tag}."""
    tags = {}

    def keep(m):
        k = f"\x00{len(tags)}\x00"
        tags[k] = "{hashtag|\\#|" + m.group(1) + "}"
        return k

    text = re.sub(r"#(\w+)", keep, text)
    text = re.sub(r"([\\|{}@\[\]()<>#*_~])", r"\\\1", text)
    for k, v in tags.items():
        text = text.replace(k, v)
    return text


def _person_urn(token):
    if os.environ.get("LINKEDIN_PERSON_URN"):
        return os.environ["LINKEDIN_PERSON_URN"]
    r = requests.get("https://api.linkedin.com/v2/userinfo",
                     headers={"Authorization": f"Bearer {token}"}, timeout=30)
    r.raise_for_status()
    return "urn:li:person:" + r.json()["sub"]


def post(text: str) -> str:
    token = os.environ["LINKEDIN_ACCESS_TOKEN"]
    body = {
        "author": _person_urn(token),
        "commentary": _little_text(text),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                         "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    r = requests.post(
        "https://api.linkedin.com/rest/posts",
        headers={"Authorization": f"Bearer {token}", "LinkedIn-Version": _version(),
                 "X-Restli-Protocol-Version": "2.0.0", "Content-Type": "application/json"},
        json=body, timeout=60)
    if r.status_code >= 300:
        raise RuntimeError(redact(f"LinkedIn error {r.status_code}: {r.text[:500]}"))
    post_id = r.headers.get("x-restli-id", "")
    return f"https://www.linkedin.com/feed/update/{post_id}/" if post_id else "posted"
