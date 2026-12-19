"""Fetch fresh world-news headlines from public RSS/Atom feeds."""
import hashlib
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

UA = {"User-Agent": "Mozilla/5.0 (news-shorts bot; +https://github.com)"}
TAG_RE = re.compile(r"<[^>]+>")


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _text(el, *names):
    for child in el:
        if _local(child.tag) in names:
            if child.text and child.text.strip():
                return child.text.strip()
            href = child.attrib.get("href")
            if href:
                return href
    return ""


def _parse_date(s):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def _clean(s, limit=400):
    s = html.unescape(TAG_RE.sub(" ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


def story_key(title):
    norm = re.sub(r"[^a-z0-9 ]", "", title.lower())
    norm = " ".join(w for w in norm.split() if len(w) > 3)[:80]
    return hashlib.sha1(norm.encode()).hexdigest()[:16]


def fetch_feed(url, timeout=20):
    r = requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    source = ""
    for el in root.iter():
        if _local(el.tag) in ("channel", "feed"):
            source = _text(el, "title")
            break
    items = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        title = _clean(_text(el, "title"), 200)
        if not title:
            continue
        # Google News titles end with " - Publisher"
        pub = ""
        if "news.google.com" in url and " - " in title:
            title, pub = title.rsplit(" - ", 1)
        items.append({
            "title": title,
            "summary": _clean(_text(el, "description", "summary", "content")),
            "link": _text(el, "link", "guid", "id"),
            "published": _parse_date(_text(el, "pubdate", "published", "updated", "date")),
            "source": pub or source or url.split("/")[2],
        })
    return items


def get_candidates(feeds, seen_keys, max_age_hours=30, limit=45):
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max_age_hours)
    out, keys = [], set(seen_keys)
    for url in feeds:
        try:
            items = fetch_feed(url)
            print(f"  feed ok  {len(items):3d}  {url}")
        except Exception as e:
            print(f"  feed FAIL      {url}: {e}")
            continue
        for it in items[:25]:
            if it["published"] and it["published"] < cutoff:
                continue
            k = story_key(it["title"])
            if k in keys:
                continue
            keys.add(k)
            it["key"] = k
            out.append(it)
    # Newest first, then interleave so every source is represented
    out.sort(key=lambda x: x["published"] or now, reverse=True)
    for it in out:
        it["published"] = it["published"].isoformat() if it["published"] else ""
    return out[:limit]
