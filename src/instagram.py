"""Publish a Reel to an Instagram Professional account (Instagram Graph API, Facebook Login).

Needs secrets:
  IG_USER_ID     - the Instagram Business/Creator account id (printed by ig_setup.py)
  IG_PAGE_TOKEN  - a long-lived Facebook Page access token (printed by ig_setup.py, does not expire)
"""
import os
import time

import requests

VERSION = "v26.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{VERSION}"


def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API {r.status_code}: {r.text[:400]}")
    return r.json()


def publish_reel(path, caption, track):
    ig, token = os.environ["IG_USER_ID"], os.environ["IG_PAGE_TOKEN"]

    size = os.path.getsize(path)
    container = None
    last = None
    for attempt in range(1, 4):  # Meta's upload endpoint sometimes fails once; try up to 3 times
        try:
            # 1. create a container for a resumable upload
            params = {
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": caption,
                "share_to_feed": "true",
                "access_token": token,
            }
            if track.get("is_ai_generated"):
                params["is_ai_generated"] = "true"
            container = _check(requests.post(f"{GRAPH}/{ig}/media", data=params, timeout=60))["id"]
            print(f"  container {container} (attempt {attempt})")

            # 2. upload the file bytes (header variants differ per attempt, in case Meta is picky)
            with open(path, "rb") as f:
                body = f.read()
            ctype = ["application/octet-stream", "application/x-www-form-urlencoded", "video/mp4"][attempt - 1]
            r = requests.post(f"{RUPLOAD}/{container}", data=body, timeout=900, headers={
                "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
                "Content-Type": ctype})
            print(f"  upload response {r.status_code} (content-type {ctype}, {size} bytes) "
                  f"trace={r.headers.get('x-fb-trace-id', '-')}: {r.text[:300]}")
            _check(r)
            print("  video uploaded, waiting for Instagram to process it")
            break
        except RuntimeError as e:
            last = e
            print(f"  upload attempt {attempt} failed: {e}")
            time.sleep(20)
    else:
        raise last

    # 3. wait until processed
    status = None
    for _ in range(40):  # up to ~10 minutes
        time.sleep(15)
        status = _check(requests.get(f"{GRAPH}/{container}", timeout=30, params={
            "fields": "status_code,status", "access_token": token}))
        code = status.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {status}")
    else:
        raise RuntimeError(f"Instagram processing timed out: {status}")

    # 4. publish
    media_id = _check(requests.post(f"{GRAPH}/{ig}/media_publish", timeout=60, data={
        "creation_id": container, "access_token": token}))["id"]
    print(f"  published Instagram reel {media_id}")
    return media_id
