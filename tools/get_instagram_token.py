"""Get a NON-EXPIRING Instagram publishing token + your IG_USER_ID — run on your computer.

Before running:
- Instagram @applygstregistration must be a Professional (Business/Creator) account
  and linked to a Facebook Page.
- Create a Meta app (developers.facebook.com -> My Apps -> Create App -> "Other" -> "Business").
- Open Graph API Explorer (developers.facebook.com/tools/explorer), select your app, add permissions:
  instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement
  (business_management sirf tab add karein jab Page "Business Manager" ke andar ho aur bina iske Page na dikhe)
  -> "Generate Access Token" -> copy that short-lived token.

pip install requests ;  python tools/get_instagram_token.py
"""
import requests

V = "v23.0"
G = f"https://graph.facebook.com/{V}"
app_id = input("Meta App ID: ").strip()
app_secret = input("Meta App Secret: ").strip()
short = input("Graph API Explorer wala short token: ").strip()

long_user = requests.get(f"{G}/oauth/access_token", params={
    "grant_type": "fb_exchange_token", "client_id": app_id,
    "client_secret": app_secret, "fb_exchange_token": short}, timeout=30).json()
if "access_token" not in long_user:
    raise SystemExit(long_user)

pages = requests.get(f"{G}/me/accounts", params={
    "access_token": long_user["access_token"],
    "fields": "name,access_token,instagram_business_account{id,username}"}, timeout=30).json()
for p in pages.get("data", []):
    ig = p.get("instagram_business_account")
    if ig:
        print(f"\nPage: {p['name']}  ->  Instagram @{ig.get('username')}")
        print("IG_USER_ID      =", ig["id"])
        print("IG_ACCESS_TOKEN =", p["access_token"])
        print("(Ye Page token expire nahi hota, jab tak aap password/permission na badlein.)")
        break
else:
    raise SystemExit("Koi Facebook Page Instagram Business account se linked nahi mila. " + str(pages))
