"""Publish a Reel to an Instagram Professional account (Instagram Graph API, Facebook Login).

Needs secrets:
  IG_USER_ID     - the Instagram Business/Creator account id (printed by ig_setup.py)
  IG_PAGE_TOKEN  - a long-lived Facebook Page access token (printed by ig_setup.py, does not expire)

How the video reaches Instagram:
  1. (preferred) the mp4 is published on this repo's own GitHub Pages site (docs/reels/), Instagram
     downloads it from that public link ("video_url" method), and the file is removed afterwards.
  2. (fallback) direct resumable upload to Instagram's upload server.
"""
import json
import os
import secrets
import shutil
import subprocess
import time

import requests

VERSION = "v26.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{VERSION}"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIT = ["git", "-c", "user.name=news-shorts-bot", "-c", "user.email=actions@users.noreply.github.com"]


def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API {r.status_code}: {r.text[:400]}")
    return r.json()


def _git(*args, check=True):
    r = subprocess.run(GIT + list(args), cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()[:300]}")
    return r


def _site_url():
    with open(os.path.join(ROOT, "settings.json"), encoding="utf-8") as f:
        url = json.load(f).get("site_url", "")
    if not url.startswith("https://"):
        raise RuntimeError("settings.json needs a https site_url for the Pages method")
    return url if url.endswith("/") else url + "/"


def _publish_on_pages(path):
    """Commit the mp4 to docs/reels/, push, wait until Pages serves it. Returns (public_url, repo_relpath)."""
    name = f"reel_{time.strftime('%Y%m%d')}_{secrets.token_hex(4)}.mp4"
    rel = f"docs/reels/{name}"
    os.makedirs(os.path.join(ROOT, "docs", "reels"), exist_ok=True)
    shutil.copyfile(path, os.path.join(ROOT, rel))
    _git("add", rel)
    _git("commit", "-m", f"temp reel for Instagram ({name})")
    _git("pull", "--rebase", "--autostash", check=False)
    _git("push")
    url = _site_url() + f"reels/{name}"
    size = os.path.getsize(path)
    print(f"  waiting for GitHub Pages to serve {url}")
    for _ in range(60):  # up to ~10 minutes
        time.sleep(10)
        try:
            r = requests.get(url, headers={"Range": "bytes=0-1"}, timeout=30, stream=True)
            ok = r.status_code in (200, 206) and "video" in r.headers.get("content-type", "")
            r.close()
        except requests.RequestException:
            ok = False
        if ok:
            print("  link is live")
            return url, rel
    raise RuntimeError(f"Pages did not serve the video in time ({size} bytes): {url}")


def _publish_cover(cover):
    """Same trick as the video: Instagram needs a public https link for the cover image."""
    name = f"cover_{time.strftime('%Y%m%d')}_{secrets.token_hex(4)}.jpg"
    rel = f"docs/reels/{name}"
    os.makedirs(os.path.join(ROOT, "docs", "reels"), exist_ok=True)
    shutil.copyfile(cover, os.path.join(ROOT, rel))
    _git("add", rel)
    _git("commit", "-m", f"temp cover for Instagram ({name})")
    _git("pull", "--rebase", "--autostash", check=False)
    _git("push")
    url = _site_url() + f"reels/{name}"
    for _ in range(40):
        time.sleep(10)
        try:
            r = requests.get(url, timeout=30, stream=True)
            ok = r.status_code == 200 and "image" in r.headers.get("content-type", "")
            r.close()
        except requests.RequestException:
            ok = False
        if ok:
            return url, rel
    raise RuntimeError("Pages did not serve the cover in time")


def _remove_from_pages(rel):
    try:
        _git("rm", "-f", rel)
        _git("commit", "-m", "remove temp reel")
        _git("pull", "--rebase", "--autostash", check=False)
        _git("push")
        print("  temporary video removed from the site")
    except Exception as e:  # noqa: BLE001 - cleanup must never fail the post
        print(f"  could not remove temporary video ({e}); delete {rel} by hand later")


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


def _via_video_url(ig, token, path, caption, track, cover=None):
    cover_url = cover_rel = None
    if cover:
        try:
            cover_url, cover_rel = _publish_cover(cover)
        except Exception as e:  # noqa: BLE001 - post without a custom cover rather than not at all
            print(f"  cover skipped ({e})")
    url, rel = _publish_on_pages(path)
    try:
        params = _base_params(caption, track, token)
        params["video_url"] = url
        if cover_url:
            params["cover_url"] = cover_url
        container = _check(requests.post(f"{GRAPH}/{ig}/media", data=params, timeout=60))["id"]
        print(f"  container {container} (video_url method)")
        return _wait_and_publish(ig, token, container)
    finally:
        _remove_from_pages(rel)
        if cover_rel:
            _remove_from_pages(cover_rel)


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


def _diagnose(ig, token):
    """Print what Meta says about this account/token (never prints the token itself)."""
    def get(path, **params):
        r = requests.get(f"{GRAPH}/{path}", params={**params, "access_token": token}, timeout=30)
        try:
            body = r.json()
        except ValueError:
            body = {"raw": r.text[:200]}
        usage = {k: v for k, v in r.headers.items() if k.lower().startswith("x-") and "usage" in k.lower()}
        return r.status_code, body, usage
    checks = [
        ("account", ig, {"fields": "username,media_count,followers_count"}),
        ("token owner", "me", {"fields": "id,name"}),
        ("permissions", "me/permissions", {}),
        ("token info", "debug_token", {"input_token": token}),
    ]
    for label, path, params in checks:
        try:
            code, body, usage = get(path, **params)
            if "error" in body:
                e = body["error"]
                print(f"  [ig-check] {label}: HTTP {code} error {e.get('code')}/{e.get('error_subcode')}: {e.get('message')}")
            else:
                data = body.get("data", body)
                if label == "permissions":
                    data = {d["permission"]: d["status"] for d in body.get("data", [])}
                if label == "token info":
                    data = {k: data.get(k) for k in ("is_valid", "type", "app_id", "expires_at", "data_access_expires_at", "scopes")}
                print(f"  [ig-check] {label}: HTTP {code} {json.dumps(data)[:600]}")
            if usage:
                print(f"  [ig-check] {label} usage headers: {usage}")
        except Exception as ex:  # noqa: BLE001 - diagnostics must never break posting
            print(f"  [ig-check] {label}: could not check ({ex})")


def publish_reel(path, caption, track, cover=None):
    ig, token = os.environ["IG_USER_ID"], os.environ["IG_PAGE_TOKEN"]
    _diagnose(ig, token)
    try:
        return _via_video_url(ig, token, path, caption, track, cover)
    except Exception as e:  # noqa: BLE001 - fall back to the other method
        print(f"  video_url method failed: {e}")
        print("  trying resumable upload instead")
    return _via_resumable(ig, token, path, caption, track)
