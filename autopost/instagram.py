"""Publish a carousel on an Instagram Professional (Business/Creator) account
via the official Instagram Graph API (Facebook login route).

Needs: IG_USER_ID and IG_ACCESS_TOKEN (a Facebook Page access token made from a
long-lived user token — such a Page token does not expire).
Images must be JPEG at a public URL (we use the GitHub raw URL of this repo).
"""
import os
import time

import requests

from .safety import redact


def _base():
    return f"https://graph.facebook.com/{os.environ.get('IG_GRAPH_VERSION', 'v23.0')}"


def _call(method, path, **params):
    tok = os.environ["IG_ACCESS_TOKEN"]
    try:
        if method == "POST":  # token goes in the request body, never in the URL
            r = requests.post(f"{_base()}/{path}", data={**params, "access_token": tok}, timeout=120)
        else:
            r = requests.get(f"{_base()}/{path}", params=params,
                             headers={"Authorization": f"OAuth {tok}"}, timeout=120)
        js = r.json()
    except Exception as e:
        raise RuntimeError(redact(f"Instagram network error on {path}: {e}")) from None
    if "error" in js:
        raise RuntimeError(redact(f"Instagram error on {path}: {js['error'].get('message')}"))
    return js


def _wait(container_id):
    for _ in range(30):
        st = _call("GET", container_id, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram container {container_id} status {st}")
        time.sleep(5)
    raise RuntimeError("Instagram container not ready in time")


def _ig_user_id():
    """Instagram account ID linked to the Facebook Page whose token we hold.
    Found automatically (so a wrong IG_USER_ID secret can't break posting);
    IG_USER_ID is only used if the lookup fails."""
    try:
        me = _call("GET", "me", fields="instagram_business_account")
        found = (me.get("instagram_business_account") or {}).get("id")
        if found:
            return found
        print("Instagram: is Page token se koi Instagram account linked nahi mila.")
    except Exception as e:
        print(f"Instagram: account lookup failed ({e}).")
    ig = os.environ.get("IG_USER_ID", "").strip()
    if not ig:
        raise RuntimeError("Instagram account not found: link Instagram to the Facebook Page "
                           "and use that Page's access token in IG_ACCESS_TOKEN.")
    return ig


def post_carousel(image_urls, caption):
    ig = _ig_user_id()
    children = []
    for url in image_urls:
        c = _call("POST", f"{ig}/media", image_url=url, is_carousel_item="true")
        children.append(c["id"])
    for c in children:
        _wait(c)
    parent = _call("POST", f"{ig}/media", media_type="CAROUSEL",
                   children=",".join(children), caption=caption)
    _wait(parent["id"])
    pub = _call("POST", f"{ig}/media_publish", creation_id=parent["id"])
    link = _call("GET", pub["id"], fields="permalink").get("permalink", "")
    return link or pub["id"]
