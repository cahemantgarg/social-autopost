"""Publish a post (text + the day's slides) on your personal LinkedIn profile via the official API.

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


def _headers(token):
    return {"Authorization": f"Bearer {token}", "LinkedIn-Version": _version(),
            "X-Restli-Protocol-Version": "2.0.0", "Content-Type": "application/json"}


def _upload_image(token, owner, path):
    """Upload one slide to LinkedIn and return its image URN."""
    r = requests.post("https://api.linkedin.com/rest/images?action=initializeUpload",
                      headers=_headers(token), json={"initializeUploadRequest": {"owner": owner}}, timeout=30)
    if r.status_code >= 300:
        raise RuntimeError(f"image init {r.status_code}: {r.text[:200]}")
    v = r.json()["value"]
    with open(path, "rb") as f:
        up = requests.put(v["uploadUrl"], data=f.read(), headers={"Authorization": f"Bearer {token}"}, timeout=60)
    if up.status_code >= 300:
        raise RuntimeError(f"image upload {up.status_code}")
    return v["image"]


def _upload_all(token, owner, images):
    """All slides or none: any problem returns [] so the post still goes out as text."""
    try:
        return [_upload_image(token, owner, p) for p in images]
    except Exception as e:
        print(redact(f"LinkedIn slides upload nahi hui, sirf text jayega: {e}"))
        return []


def post(text: str, images=(), alt: str = "") -> str:
    token = os.environ["LINKEDIN_ACCESS_TOKEN"]
    author = _person_urn(token)
    body = {
        "author": author,
        "commentary": _little_text(text),
        "visibility": "PUBLIC",
        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                         "thirdPartyDistributionChannels": []},
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    urns = _upload_all(token, author, images)
    if len(urns) == 1:
        body["content"] = {"media": {"id": urns[0], "altText": alt[:300]}}
    elif urns:
        body["content"] = {"multiImage": {"images": [
            {"id": u, "altText": f"{alt[:280]} - slide {i}"} for i, u in enumerate(urns, 1)]}}

    def send():
        return requests.post("https://api.linkedin.com/rest/posts", headers=_headers(token), json=body, timeout=60)

    r = send()
    # Retry as text only when LinkedIn clearly rejected the slides (400/422). Never after a timeout or 5xx:
    # the post may already be live, and a retry would publish it twice.
    if "content" in body and r.status_code in (400, 422):
        print(redact(f"LinkedIn ne slides wali post nahi li ({r.status_code}: {r.text[:200]}), sirf text bhej rahe hain"))
        del body["content"]
        r = send()
    if r.status_code >= 300:
        raise RuntimeError(redact(f"LinkedIn error {r.status_code}: {r.text[:500]}"))
    post_id = r.headers.get("x-restli-id", "")
    return f"https://www.linkedin.com/feed/update/{post_id}/" if post_id else "posted"
