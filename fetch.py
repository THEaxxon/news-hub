"""Read every source in sources.json and write site/news.json."""
import calendar, html, json, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import feedparser

import channels

ROOT = Path(__file__).parent
UA = "Mozilla/5.0 (compatible; NewsHub/1.0; personal feed reader)"
MAX_AGE_DAYS = 14
PER_SOURCE = 30
SUMMARY = 350

# First match wins. English and German word starts.
TOPICS = [
    ("Animals", r"animal|wildlife|species|bird|whale|shark|fish|insect|bee|wolf|wolves|bear|elephant|frog|snake|dog|cat|octopus|mosquito|bee ?keeper|reindeer|insects|tier|vogel|vögel|wale|insekt|biene"),
    ("Oceans", r"ocean|sea|coral|reef|marine|meer|ozean|koralle"),
    ("Climate", r"climate|pollut|hurricane|warming|emission|carbon|heatwave|flood|drought|wildfire|glacier|klima|hitze|dürre|gletscher"),
    ("Energy", r"energy|solar|wind|coal|oil|gas|nuclear|batter|energie|kohle|atomkraft"),
    ("Nature", r"forest|tree|plant|nature|biodivers|conservation|river|wald|pflanz|natur|artenvielfalt"),
    ("Space", r"space|nasa|planet|moon|mars|asteroid|galax|telescope|astronom|weltraum|mond"),
    ("Health", r"health|disease|virus|cancer|brain|vaccine|medic|gesundheit|krankheit|krebs|gehirn"),
    ("Gaming", r"game|gaming|steam|playstation|xbox|nintendo|twitch|streamer"),
    ("Tech", r"tech|ai\b|robot|computer|software|quantum|internet|ki\b"),
]
TOPIC_RES = [(name, re.compile(rf"\b(?:{words})(?:s|es)?\b" if name in ("Animals", "Oceans", "Energy", "Space")
                                else rf"\b(?:{words})", re.I)) for name, words in TOPICS]
STOP = set("the a an and or of to in on for with is are was how why what new from as at by after over its it "
           "this that could can will says study der die das und ein eine für mit von ist sind wie warum".split())


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read(5_000_000)


class FeedLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("type") in ("application/rss+xml", "application/atom+xml") and a.get("href"):
            self.found.append(a["href"])


def web_url(url, base=""):
    url = urljoin(base, html.unescape(url or "").strip())
    return url if url.startswith(("http://", "https://")) else ""


def feed_image(e, link):
    """The picture a feed entry carries, if it has one."""
    found = [m.get("url") for m in e.get("media_content", [])
             if m.get("medium", "image") == "image" and not m.get("type", "image").startswith(("video", "audio"))]
    found += [m.get("url") for m in e.get("media_thumbnail", [])]
    found += [x.get("href") for x in e.get("enclosures", []) if x.get("type", "").startswith("image")]
    body = e.get("summary", "") + "".join(c.get("value", "") for c in e.get("content", []))
    found += re.findall(r"""<img[^>]+?\ssrc=["']([^"']+)""", body)
    # Skip tracking pixels and emoji.
    return next((u for u in (web_url(x, link) for x in found if x)
                 if u and not re.search(r"pixel|emoji|gravatar|feedburner|\.gif", u)), "")


class Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        key = a.get("property") or a.get("name")
        if tag == "meta" and key and a.get("content"):
            self.tags.setdefault(key.lower(), a["content"])


def fill_from_page(item):
    """Ask the article page for a picture or overview the feed left out."""
    try:
        meta = Meta()
        meta.feed(get(item["link"]).decode("utf-8", "replace"))
    except Exception:
        return
    item["image"] = item["image"] or web_url(meta.tags.get("og:image"), item["link"])
    item["summary"] = item["summary"] or clean(meta.tags.get("og:description"), SUMMARY)


def load_feed(src):
    """Use the listed feed; otherwise find one from the website's own page."""
    if src.get("feed"):
        try:
            parsed = feedparser.parse(get(src["feed"]))
            if parsed.entries:
                return parsed
        except Exception:
            if not src.get("url"):
                raise
    if src.get("url"):
        finder = FeedLinks()
        finder.feed(get(src["url"]).decode("utf-8", "replace"))
        for href in finder.found:
            parsed = feedparser.parse(get(urljoin(src["url"], href)))
            if parsed.entries:
                return parsed
    raise ValueError("no readable feed found")


def clean(text, limit):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def topic_of(text):
    return next((name for name, rx in TOPIC_RES if rx.search(text)), "Other")


def read_source(src, popular=False):
    now = time.time()
    items = []
    for rank, e in enumerate(load_feed(src).entries):
        title, link = clean(e.get("title"), 200), e.get("link", "")
        if not title or not link.startswith(("http://", "https://")):
            continue
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        when = min(calendar.timegm(stamp), now) if stamp else None
        if when and now - when > MAX_AGE_DAYS * 86400:
            continue
        # Popular feeds' summaries are only link boilerplate.
        summary = "" if popular else clean(e.get("summary"), SUMMARY)
        # Google News names the publisher separately; its own links only redirect.
        site = e.get("source", {}).get("href") or link
        items.append({"image": feed_image(e, link), "site": urlsplit(site).hostname or "",
                      "title": title, "link": link, "summary": summary, "time": when,
                      "source": src["name"], "section": src.get("section", "interesting"),
                      "lang": src.get("lang", "en"), "topic": topic_of(f"{title} {summary}"),
                      "rank": rank})
    items.sort(key=lambda i: i["time"] or 0, reverse=True) if not popular else None
    return items[:10 if popular else PER_SOURCE]


def words(title):
    return {w for w in re.findall(r"\w{3,}", title.lower()) if w not in STOP}


def mark_shared(items):
    """Note which other outlets have a similar headline."""
    bags = [words(i["title"]) for i in items]
    for a, item in enumerate(items):
        also = set()
        for b, other in enumerate(items):
            common = bags[a] & bags[b]
            if other["source"] != item["source"] and len(common) >= 3 \
                    and len(common) / len(bags[a] | bags[b]) >= 0.25:
                also.add(other["source"])
        item["also"] = sorted(also)


def collect(sources, popular=False):
    def one(src):
        try:
            found = read_source(src, popular)
            return found, {"name": src["name"], "ok": True, "count": len(found)}
        except Exception as err:
            print(f"FAILED {src['name']}: {err}", file=sys.stderr)
            return [], {"name": src["name"], "ok": False, "count": 0}

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(one, sources))
    return [i for found, _ in results for i in found], [status for _, status in results]


def main():
    config = json.loads((ROOT / "sources.json").read_text("utf-8"))
    items, status = collect(config["sources"])
    popular, popular_status = collect(config["popular"], popular=True)
    if not items:
        sys.exit("No source could be read; keeping the previous news.json.")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(fill_from_page, [i for i in items if not (i["image"] and i["summary"])]))
    mark_shared(items)
    items.sort(key=lambda i: i["time"] or 0, reverse=True)
    popular.sort(key=lambda i: i["rank"])
    now = int(time.time())
    out = {"channels": channels.pick(items, now), "updated": now, "items": items, "popular": popular,
           "status": status + popular_status, "links": config.get("links", []),
           "reddit": config.get("reddit", {}), "x": config.get("x", {})}
    (ROOT / "site" / "news.json").write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    print(f"{len(items)} stories, {len(popular)} popular, "
          f"{sum(s['ok'] for s in status)}/{len(status)} sources ok")

    # An extra tab; a problem here must not stop the main news from publishing.
    try:
        import experimental
        experimental.build(ROOT / "site" / "experimental.json")
    except Exception as err:
        print(f"FAILED experimental tab: {err}", file=sys.stderr)


if __name__ == "__main__":
    main()
