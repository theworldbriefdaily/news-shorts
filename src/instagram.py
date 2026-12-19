"""Publish a Reel to an Instagram Professional account (Instagram Graph API, Facebook Login).

Needs secrets:
  IG_USER_ID     - the Instagram Business/Creator account id (printed by ig_setup.py)
  IG_PAGE_TOKEN  - a long-lived Facebook Page access token (printed by ig_setup.py, does not expire)

How the video reaches Instagram:
  1. (preferred) the file is put on a free temporary public link (litterbox, auto-deleted after 24h)
     and Instagram downloads it from there  -> "video_url" method.
  2. (fallback) direct resumable upload to Instagram's upload server.
"""
import os
import time

import requests

VERSION = "v26.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{VERSION}"
TEMP_HOST = "https://litterbox.catbox.moe/resources/internals/api.php"


def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API {r.status_code}: {r.text[:400]}")
    return r.json()


def _host_temporarily(path):
    """Upload the mp4 to a free 24h temporary host and return its public URL."""
    with open(path, "rb") as f:
        r = requests.post(TEMP_HOST, data={"reqtype": "fileupload", "time": "24h"},
                          files={"fileToUpload": (os.path.basename(path), f, "video/mp4")}, timeout=600)
    url = r.text.strip()
    if r.status_code >= 400 or not url.startswith("https://"):
        raise RuntimeError(f"temporary host failed {r.status_code}: {r.text[:200]}")
    print(f"  temporary link ready: {url}")
    return url


def _base_params(caption, track, token):
    params = {"media_type": "REELS", "caption": caption, "share_to_feed": "true", "access_token": token}
    if track.get("is_ai_generated"):
        params["is_ai_generated"] = "true"
    return params


def _wait_and_publish(ig, token, container):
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

    media_id = _check(requests.post(f"{GRAPH}/{ig}/media_publish", timeout=60, data={
        "creation_id": container, "access_token": token}))["id"]
    print(f"  published Instagram reel {media_id}")
    return media_id


def _via_video_url(ig, token, path, caption, track):
    url = _host_temporarily(path)
    params = _base_params(caption, track, token)
    params["video_url"] = url
    container = _check(requests.post(f"{GRAPH}/{ig}/media", data=params, timeout=60))["id"]
    print(f"  container {container} (video_url method)")
    return _wait_and_publish(ig, token, container)


def _via_resumable(ig, token, path, caption, track):
    params = _base_params(caption, track, token)
    params["upload_type"] = "resumable"
    container = _check(requests.post(f"{GRAPH}/{ig}/media", data=params, timeout=60))["id"]
    print(f"  container {container} (resumable method)")
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        body = f.read()
    r = requests.post(f"{RUPLOAD}/{container}", data=body, timeout=900, headers={
        "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
        "Content-Type": "application/octet-stream"})
    print(f"  upload response {r.status_code}: {r.text[:300]}")
    _check(r)
    return _wait_and_publish(ig, token, container)


def publish_reel(path, caption, track):
    ig, token = os.environ["IG_USER_ID"], os.environ["IG_PAGE_TOKEN"]
    try:
        return _via_video_url(ig, token, path, caption, track)
    except Exception as e:  # noqa: BLE001 - fall back to the other method
        print(f"  video_url method failed: {e}")
        print("  trying resumable upload instead")
    return _via_resumable(ig, token, path, caption, track)
