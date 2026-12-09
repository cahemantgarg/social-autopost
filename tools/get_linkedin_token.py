"""Get a LinkedIn access token (valid 60 days) — run this on YOUR computer.

1. pip install requests
2. python tools/get_linkedin_token.py
3. Enter Client ID and Client Secret of your LinkedIn app, log in in the browser
   that opens, and copy the printed token into the GitHub secret LINKEDIN_ACCESS_TOKEN.

In the LinkedIn app's Auth tab, add this Redirect URL:  http://localhost:8765/callback
"""
import http.server
import secrets
import urllib.parse
import webbrowser

import requests

REDIRECT = "http://localhost:8765/callback"
cid = input("LinkedIn Client ID: ").strip()
csec = input("LinkedIn Client Secret: ").strip()
state = secrets.token_urlsafe(16)
url = "https://www.linkedin.com/oauth/v2/authorization?" + urllib.parse.urlencode({
    "response_type": "code", "client_id": cid, "redirect_uri": REDIRECT,
    "state": state, "scope": "openid profile w_member_social"})
code = {}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if q.get("state", [""])[0] == state:
            code["v"] = q.get("code", [""])[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write("Ho gaya! Ab terminal dekhiye.".encode())

    def log_message(self, *a):
        pass


print("Browser khul raha hai... LinkedIn par Allow dabaiye.")
webbrowser.open(url)
srv = http.server.HTTPServer(("localhost", 8765), H)
while "v" not in code:
    srv.handle_request()
r = requests.post("https://www.linkedin.com/oauth/v2/accessToken", data={
    "grant_type": "authorization_code", "code": code["v"], "redirect_uri": REDIRECT,
    "client_id": cid, "client_secret": csec}, timeout=30)
r.raise_for_status()
js = r.json()
print("\nLINKEDIN_ACCESS_TOKEN =\n" + js["access_token"])
print(f"\nYe token {js.get('expires_in', 0) // 86400} din chalega. Uske baad ye script dobara chalaiye.")
