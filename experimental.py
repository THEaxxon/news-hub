"""The Experimental tab: a few fresh stories from each of hundreds of feeds.

experimental.json lists [category, feed address] pairs. Add or remove lines freely.
"""
import calendar, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import feedparser

from fetch import clean, feed_image, get

MAX_AGE_HOURS = 48
PER_SITE = 3
LIMIT = 1200


def read(entry):
    category, url = entry
    now = time.time()
    try:
        feed = feedparser.parse(get(url, timeout=12))
        language = (feed.feed.get("language") or "en")[:2].lower()
        if language not in ("en", "de"):
            return url, []
        name = clean(feed.feed.get("title"), 45) or urlsplit(url).hostname
        found = []
        for e in feed.entries:
            title, link = clean(e.get("title"), 200), e.get("link", "")
            stamp = e.get("published_parsed") or e.get("updated_parsed")
            # Undated or future-dated stories would sit on top forever.
            if not title or not stamp or not link.startswith(("http://", "https://")):
                continue
            # Some feeds declare no language; skip headlines in other alphabets.
            if sum(c.isalpha() and ord(c) > 0x24F for c in title) > 5:
                continue
            when = calendar.timegm(stamp)
            if not now - MAX_AGE_HOURS * 3600 < when <= now + 3600:
                continue
            found.append({"title": title, "link": link, "summary": clean(e.get("summary"), 260),
                          "time": min(when, int(now)), "source": name, "topic": category, "lang": language,
                          "image": feed_image(e, link), "site": urlsplit(link).hostname or ""})
        found.sort(key=lambda i: i["time"], reverse=True)
        return url, found[:PER_SITE]
    except Exception as err:
        print(f"skipped {url}: {err}", file=sys.stderr)
        return url, None


def build(out_path):
    feeds = json.loads((Path(__file__).parent / "experimental.json").read_text("utf-8"))
    with ThreadPoolExecutor(32) as pool:
        results = list(pool.map(read, feeds))
    items, links, titles = [], set(), set()
    for item in sorted((i for _, found in results for i in found or []), key=lambda i: i["time"], reverse=True):
        if item["link"] not in links and item["title"].lower() not in titles:
            links.add(item["link"])
            titles.add(item["title"].lower())
            items.append(item)
    items = items[:LIMIT]
    out = {"updated": int(time.time()), "items": items,
           "failed": [url for url, found in results if found is None]}
    out_path.write_text(json.dumps(out, ensure_ascii=False), "utf-8", errors="replace")
    print(f"experimental: {len(items)} stories from {len({i['source'] for i in items})} websites; "
          f"{len(out['failed'])} of {len(feeds)} feeds failed")
