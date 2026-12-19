"""ONE-TIME SETUP — run this on your own computer (not on GitHub).

1. Put the OAuth client file you downloaded from Google Cloud next to this script
   and name it  client_secret.json
2. pip install google-auth-oauthlib
3. python get_token.py
4. A browser opens -> sign in with the Google account that owns your YouTube channel
   -> choose the channel -> Allow.
5. Copy the three values printed at the end into your GitHub repo secrets.
"""
import json

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

with open("client_secret.json") as f:
    info = json.load(f)
info = info.get("installed") or info.get("web")

print("\n=========== copy these into GitHub > Settings > Secrets > Actions ===========")
print("YT_CLIENT_ID     =", info["client_id"])
print("YT_CLIENT_SECRET =", info["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)
print("==============================================================================")
print("Keep these private. Never commit client_secret.json to GitHub.")
