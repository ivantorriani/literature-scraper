"""The scrape job: check every source and save the best recent articles for each Topic."""
import hashlib
import html
import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin

import feedparser
import trafilatura

from .sources import SOURCES, TOPICS
from .web import fetch as fetch_from_web

PER_TOPIC = 10
EXTRACT = 300  # characters of each article's own description that may be saved
PAGE_ARTICLES = 12  # newest links to open on a site without a feed

TOPIC_WORDS = {
    "computer-vision": r"computer vision|vision|visual|image|video|pixel|segmentation|object detection|"
                       r"detector|3d|gaussian splatting|nerf|depth estimation|camera|opencv|yolo|ocr|pose estimation",
    "company-research": r"research|paper|study|model|benchmark|evaluat\w+|training|reasoning|safety|alignment|"
                        r"interpretability|dataset|algorithm|agents?|learning|science|discover\w*",
}


def scrape(root, fetch, now, today, sources=SOURCES):
    """Save data/articles.json under root. `today` is the reader's own date, as YYYY-MM-DD."""
    data = Path(root) / "data"
    shown_file = data / "shown.json"
    shown = json.loads(shown_file.read_text()) if shown_file.exists() else {}

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(lambda source: _read(source, fetch), sources))
    failed = [source["name"] for source, found in zip(sources, results) if found is None]
    if len(failed) == len(sources):
        raise RuntimeError("Every source failed. Is the internet connection working?")

    everything = [article for found in results if found for article in found]
    unseen = [a for a in everything if shown.get(a["id"], today) >= today]
    topics = []
    for topic_id, title in TOPICS:
        chosen = _choose([a for a in unseen if a["topic"] == topic_id], now)
        topics.append({"id": topic_id, "title": title, "articles": [
            {key: a[key] for key in ("id", "title", "source", "date", "link", "extract", "kind")} for a in chosen]})
        for article in chosen:
            shown.setdefault(article["id"], today)
        # A story that reached one Topic should not fill a place in the other.
        taken = {a["id"] for a in chosen}
        unseen = [a for a in unseen if a["id"] not in taken]

    data.mkdir(parents=True, exist_ok=True)
    _save(data / "articles.json", {"date": today, "topics": topics, "failed_sources": failed})
    _save(shown_file, shown)


def _save(path, value):
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


# --- Reading sources ---

def _read(source, fetch):
    """The source's articles, or None if it could not be read."""
    try:
        found = READERS[source["type"]](source, fetch)
    except Exception as error:
        print(f"{source['name']}: {type(error).__name__}: {error}", file=sys.stderr)
        return None
    if source.get("filter"):
        found = [a for a in found if _matches(a)]
    return found


def _article(source, title, link, published, text="", interest=0, kind="blog"):
    title = _plain(title)
    # Two versions of a story share an id: papers by arXiv number, everything else by title.
    paper = re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})", link)
    key = paper.group(1) if paper else re.sub(r"\W+", "", title.lower())
    text = _plain(text)
    return {
        "id": hashlib.sha256(key.encode()).hexdigest()[:12],
        "title": title, "link": link, "date": published.isoformat(), "source": source["name"],
        "topic": source["topic"], "trust": source.get("trust", 1), "interest": interest, "kind": kind,
        "text": text, "extract": text if len(text) <= EXTRACT else text[:EXTRACT].rsplit(" ", 1)[0] + "…",
    }


def _plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def _read_feed(source, fetch, kind="blog"):
    feed = feedparser.parse(fetch(source["url"]))
    if feed.bozo and not feed.entries and not feed.feed and not feed.version:
        raise ValueError("not a feed")
    found = []
    for entry in feed.entries:
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        if published and entry.get("title") and entry.get("link", "").startswith(("https://", "http://")):
            link = re.sub(r"^http://arxiv\.org/abs/(\d{4}\.\d+)(v\d+)?$", r"https://arxiv.org/abs/\1", entry.link)
            found.append(_article(source, entry.title, link, date(*published[:3]), entry.get("summary"), kind=kind))
    return found


def _read_arxiv(source, fetch):
    return _read_feed(source, fetch, kind="paper")


def _read_hf_papers(source, fetch):
    return [
        _article(source, paper["title"], f"https://arxiv.org/abs/{paper['id']}",
                 date.fromisoformat(paper["publishedAt"][:10]), paper.get("summary"),
                 interest=paper.get("upvotes") or 0, kind="paper")
        for paper in (item["paper"] for item in json.loads(fetch(source["url"])))
    ]


def _read_page(source, fetch):
    listing = fetch(source["url"]).decode("utf-8", "replace")
    links = []
    for href in re.findall(r'''href=["']([^"'#?]+)''', listing):
        link = urljoin(source["url"], href).rstrip("/")
        if link.startswith("https://") and re.search(source["links"], link) and link not in links:
            links.append(link)
    if not links:
        raise ValueError("no articles found on the page; its layout may have changed")

    def read(link):
        try:
            page = trafilatura.bare_extraction(fetch(link).decode("utf-8", "replace"), with_metadata=True)
            page = page.as_dict()
            return _article(source, page["title"], link, date.fromisoformat(page["date"]),
                            page.get("description") or page.get("text"))
        except Exception as error:
            print(f"{source['name']}: skipped {link}: {error}", file=sys.stderr)

    with ThreadPoolExecutor(4) as pool:
        found = [article for article in pool.map(read, links[:PAGE_ARTICLES]) if article]
    if not found:
        raise ValueError("none of the articles could be read")
    return found


READERS = {"feed": _read_feed, "arxiv": _read_arxiv, "hf-papers": _read_hf_papers, "page": _read_page}


# --- Choosing articles ---

def _matches(article):
    words = re.findall(rf"\b(?:{TOPIC_WORDS[article['topic']]})s?\b", f"{article['title']} {article['text']}", re.I)
    return len({word.lower() for word in words})


def _choose(articles, now):
    today = now.date()
    merged = {}
    for article in articles:
        same = merged.get(article["id"])
        if same is None:
            merged[article["id"]] = dict(article)
        else:
            same["interest"] = max(same["interest"], article["interest"])
            same["trust"] = max(same["trust"], article["trust"])

    def newer_than(days):
        return [a for a in merged.values() if date.fromisoformat(a["date"]) >= today - timedelta(days=days)]

    recent = newer_than(1)
    if len(recent) < PER_TOPIC:
        recent = newer_than(7)
    return _rank(recent, today)


def _rank(articles, today):
    def score(article):
        age = max(0, (today - date.fromisoformat(article["date"])).days)
        matches = _matches(article)
        relevance = min(matches, 4) / 2 if matches else -2  # e.g. a company's office announcement
        return -age + relevance + article["trust"] + math.log10(1 + article["interest"])

    # Each article already taken from a source counts against the next one, so no source fills the list.
    remaining, chosen, taken = [(score(a), a) for a in articles], [], {}
    while remaining and len(chosen) < PER_TOPIC:
        best = max(remaining, key=lambda pair: pair[0] - 0.5 * taken.get(pair[1]["source"], 0))
        remaining.remove(best)
        chosen.append(best[1])
        taken[best[1]["source"]] = taken.get(best[1]["source"], 0) + 1
    return chosen


if __name__ == "__main__":
    site, reader_date = sys.argv[1:3]
    date.fromisoformat(reader_date)
    scrape(site, fetch_from_web, datetime.now(timezone.utc), reader_date)
