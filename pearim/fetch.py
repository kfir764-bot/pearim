"""איסוף כתבות מפידי RSS. ספריית תקן בלבד."""
import hashlib
import html
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

UA = "PearimBot/0.1 (+https://pearim.co.il/about)"
TAG_RE = re.compile(r"<[^>]+>")


def clean(text):
    text = html.unescape(TAG_RE.sub(" ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_feed(xml_bytes, source):
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        title = clean(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        if not title or not link:
            continue
        summary = clean(it.findtext("description"))
        pub = it.findtext("pubDate")
        try:
            ts = parsedate_to_datetime(pub).timestamp() if pub else time.time()
        except (TypeError, ValueError):
            ts = time.time()
        items.append({
            "id": hashlib.sha1(link.encode()).hexdigest()[:12],
            "source": source,
            "title": title,
            "summary": summary,
            "url": link,
            "published": ts,
            "text": "",
        })
    return items


def fetch_all(feeds_path, fetch_full_text=False):
    feeds = json.load(open(feeds_path, encoding="utf-8"))["feeds"]
    items, errors = [], []
    for f in feeds:
        try:
            items += parse_feed(_get(f["url"]), f["source"])
        except Exception as e:  # ערוץ אחד שנופל לא עוצר את השאר
            errors.append(f"{f['source']}: {e}")
    if fetch_full_text:
        # כבוי כברירת מחדל: קריאת הכתבה המלאה תלויה בתשובה המשפטית.
        for it in items:
            try:
                it["text"] = clean(_get(it["url"]).decode("utf-8", "ignore"))[:20000]
            except Exception:
                pass
    return items, errors
