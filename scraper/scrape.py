"""The scrape job: read the sources of the reader's subjects and save the best recent articles for each."""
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

from .sources import ALWAYS
from .web import fetch as fetch_from_web

TOTAL = 20  # articles a day at most, shared between the subjects
LEAST = 3  # of those 20 are always companies' research, however many subjects there are. Of fewer, at least 1
EACH = 2  # pages in the PDF for most articles: a photo and the write-up. Some take 3
EXTRACT = 300  # characters of each article's own description that may be saved
JUDGED = 60  # articles the model reads the headlines of, for each subject the reader typed
PAGE_ARTICLES = 12  # newest links to open on a site without a feed


def scrape(root, fetch, now, today, topics, pages=None):
    """Save data/articles.json under root. `today` is the reader's own date, as YYYY-MM-DD. `topics` is {id: topic}.

    `pages` is the most pages the PDF can have. Only as many articles are chosen as should fit."""
    data = Path(root) / "data"
    shown_file = data / "shown.json"
    shown = json.loads(shown_file.read_text()) if shown_file.exists() else {}

    sources = {source["url"]: source for name in topics for source in topics[name]["own"] + topics[name]["general"]}
    with ThreadPoolExecutor(24) as pool:
        found = dict(zip(sources, pool.map(lambda source: _read(source, fetch), sources.values())))
    failed = sorted({sources[url]["name"] for url, articles in found.items() if articles is None})
    if all(articles is None for articles in found.values()):
        raise RuntimeError("Every source failed. Is the internet connection working?")

    def new(sources):
        return [a for source in sources for a in found[source["url"]] or [] if shown.get(a["id"], today) >= today]

    total = min(TOTAL, pages // EACH) if pages else TOTAL
    least = max(1, LEAST * total // TOTAL)
    ranked = {}
    for name in topics:
        topic, words, share = topics[name], topics[name]["words"], total // len(topics)
        judge = topic.get("judge")
        articles = new(topic["own"]) + [a for a in new(topic["general"]) if _about(a, words) >= (1 if judge else 2)]
        if judge:  # a subject the reader typed. It can be too narrow to have something every week
            ranked[name] = _choose(_judged(judge, articles, now, words), now, words, share, (1, 7, 30))
        elif name == ALWAYS:
            ranked[name] = _choose(articles, now, words, max(share, least), (1, 7, 30))
        else:
            ranked[name] = _choose(articles, now, words, share)
    chosen = _deal(ranked, total, least)
    for articles in chosen.values():
        for article in articles:
            shown.setdefault(article["id"], today)

    data.mkdir(parents=True, exist_ok=True)
    _save(data / "articles.json", {"date": today, "pages": pages, "failed_sources": failed, "without_sources": [
        topic["title"] for topic in topics.values() if not topic["own"] + topic["general"]], "topics": [
        {"id": name, "title": topics[name]["title"], "articles": [
            {key: a[key] for key in ("id", "title", "source", "date", "link", "extract", "kind")} for a in articles
        ]} for name, articles in chosen.items()]})
    _save(shown_file, shown)


def _save(path, value):
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def _deal(ranked, total, least):
    """Give each topic its best article in turn until there are enough, so a quiet topic's places go to the others."""
    chosen, taken, waiting = {name: [] for name in ranked}, set(), {name: iter(a) for name, a in ranked.items()}
    turns = [ALWAYS] * (least - total // len(ranked)) if ALWAYS in ranked else []
    while waiting and len(taken) < total:
        for name in turns + list(waiting):
            if name not in waiting:
                continue
            article = next((a for a in waiting[name] if a["id"] not in taken), None)
            if article is None:
                del waiting[name]
            elif len(taken) < total:
                taken.add(article["id"])
                chosen[name].append(article)
        turns = []
    return chosen


# --- Reading sources ---

def _read(source, fetch, quiet=False):
    """The source's articles, or None if it could not be read."""
    try:
        return READERS[source["type"]](source, fetch)
    except Exception as error:
        quiet or print(f"{source['name']}: {type(error).__name__}: {error}", file=sys.stderr)
        return None


def _article(source, title, link, published, text="", interest=0, kind="blog"):
    title = _plain(title)
    # Two versions of a story share an id: papers by arXiv number, everything else by title.
    paper = re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})", link)
    key = paper.group(1) if paper else re.sub(r"\W+", "", title.lower())
    text = _plain(text)
    return {
        "id": hashlib.sha256(key.encode()).hexdigest()[:12],
        "title": title, "link": link, "date": published.isoformat(), "source": source["name"],
        "trust": source["trust"], "interest": interest, "kind": kind,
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

def _about(article, words):
    """How strongly the article is about a topic: how many of its words it uses. Those in the title count double."""
    def used(text):
        return len({word.lower() for word in re.findall(rf"\b(?:{words})s?\b", text, re.I)})
    return 2 * used(article["title"]) + used(article["text"])


def _choose(articles, now, words, enough, days=(1, 7), most=TOTAL):
    """The best articles, best first. It looks back as few of the given days as it can to find enough."""
    merged = {}
    for article in articles:
        same = merged.setdefault(article["id"], dict(article))
        same["interest"] = max(same["interest"], article["interest"])
        same["trust"] = max(same["trust"], article["trust"])

    for back in days:
        recent = [a for a in merged.values() if date.fromisoformat(a["date"]) >= now.date() - timedelta(days=back)]
        if len(recent) >= enough:
            break
    return _rank(recent, now.date(), words, most)


def _judged(judge, articles, now, words):
    """The best of the articles that `judge` says are about the subject. Without the model, those that use its words most."""
    articles = _choose(articles, now, words, len(articles) + 1, (30,), JUDGED)
    try:
        return judge(articles)
    except Exception as error:
        print(f"The model could not judge the headlines: {type(error).__name__}: {error}", file=sys.stderr)
        return [a for a in articles if _about(a, words) >= 4]


def _rank(articles, today, words, most=TOTAL):
    def score(article):
        age = max(0, (today - date.fromisoformat(article["date"])).days)
        strength = _about(article, words)
        relevance = min(strength, 6) / 3 if strength else -2  # e.g. a company's office announcement
        return -age + relevance + article["trust"] + math.log10(1 + article["interest"])

    # Each article already taken from a source counts against its next one, so no source fills the list.
    remaining, chosen, taken = [(score(a), a) for a in articles], [], {}
    while remaining and len(chosen) < most:
        best = max(remaining, key=lambda pair: pair[0] - 0.5 * taken.get(pair[1]["source"], 0))
        remaining.remove(best)
        chosen.append(best[1])
        taken[best[1]["source"]] = taken.get(best[1]["source"], 0) + 1
    return chosen


if __name__ == "__main__":
    from . import request, subjects  # here because subjects uses this file
    from .models import answer
    site, reader_date = sys.argv[1:3]
    date.fromisoformat(reader_date)
    now = datetime.now(timezone.utc)
    scrape(site, fetch_from_web, now, reader_date, subjects.topics(site, fetch_from_web, answer, now),
           request.pages(site))
