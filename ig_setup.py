"""ONE-TIME SETUP for Instagram auto-posting — run on your own computer.

Before running, you need (see README, "Instagram setup"):
  - APP_ID and APP_SECRET of your Meta developer app
  - a short-lived USER token from the Graph API Explorer with these permissions:
      instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement, business_management

Usage:
  pip install requests
  python ig_setup.py APP_ID APP_SECRET SHORT_LIVED_USER_TOKEN

It prints IG_USER_ID and IG_PAGE_TOKEN (a Page token made from a long-lived user token does not expire).
"""
import sys

import requests

G = "https://graph.facebook.com/v26.0"

if len(sys.argv) != 4:
    sys.exit(__doc__)
app_id, app_secret, short = sys.argv[1:]

r = requests.get(f"{G}/oauth/access_token", params={
    "grant_type": "fb_exchange_token", "client_id": app_id,
    "client_secret": app_secret, "fb_exchange_token": short}, timeout=30)
r.raise_for_status()
long_user = r.json()["access_token"]

pages = requests.get(f"{G}/me/accounts", params={
    "fields": "name,access_token,instagram_business_account{id,username}",
    "access_token": long_user}, timeout=30).json()

found = False
for p in pages.get("data", []):
    iga = p.get("instagram_business_account")
    if not iga:
        print(f"- Page '{p['name']}' has no linked Instagram professional account, skipping")
        continue
    found = True
    print("\n================ copy into GitHub > Settings > Secrets > Actions ================")
    print(f"(Facebook Page: {p['name']}  ->  Instagram: @{iga.get('username')})")
    print("IG_USER_ID    =", iga["id"])
    print("IG_PAGE_TOKEN =", p["access_token"])
    print("==================================================================================")

if not found:
    print("No Page with a linked Instagram professional account was found. Check README steps.")
    print("Raw response:", pages)
