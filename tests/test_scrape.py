"""Runs the whole scrape job with the outside world replaced, then checks the article list it saves."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from scraper.scrape import scrape

NOW = datetime(2026, 12, 22, 16, 0, tzinfo=timezone.utc)
TODAY = "2026-12-22"

VISION = {"name": "Vision Blog", "topic": "computer-vision", "type": "feed", "url": "https://vision.test/rss"}
COMPANY = {"name": "Company", "topic": "company-research", "type": "feed", "url": "https://company.test/rss"}


def feed(*posts):
    items = "".join(
        f"<item><title>{title}</title><link>{link}</link><description>{text}</description>"
        f"<pubDate>{(NOW - timedelta(days=age)).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item>"
        for title, link, age, text in posts
    )
    return f"<rss version='2.0'><channel>{items}</channel></rss>".encode()


def posts(n, age, site="vision", start=0):
    return [(f"Image segmentation study {site} {age} {i}", f"https://{site}.test/{age}-{i}", age, "computer vision")
            for i in range(start, start + n)]


def web(pages):
    def fetch(url):
        if url not in pages:
            raise OSError("site is down")
        return pages[url]
    return fetch


def run(root, pages, sources=(VISION, COMPANY), today=TODAY):
    scrape(root, web(pages), NOW, today, list(sources))
    return json.loads((root / "data" / "articles.json").read_text())


def topic(result, name):
    return next(t for t in result["topics"] if t["id"] == name)["articles"]


def test_shows_ten_articles_for_each_topic(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(14, 0)), COMPANY["url"]: feed(*posts(14, 0, "company"))})
    assert [t["id"] for t in result["topics"]] == ["computer-vision", "company-research"]
    assert len(topic(result, "computer-vision")) == 10
    assert len(topic(result, "company-research")) == 10
    first = topic(result, "computer-vision")[0]
    assert (first["source"], first["date"]) == ("Vision Blog", "2026-12-22")
    assert first["link"].startswith("https://vision.test/")


def test_older_articles_are_ignored_when_there_are_ten_new_ones(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(5, 4), *posts(10, 0)), COMPANY["url"]: feed()})
    assert {a["date"] for a in topic(result, "computer-vision")} == {"2026-12-22"}


def test_looks_back_a_week_but_no_further_when_there_are_fewer_than_ten(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(3, 0), *posts(2, 6), *posts(4, 9)), COMPANY["url"]: feed()})
    assert [a["date"] for a in topic(result, "computer-vision")] == ["2026-12-22"] * 3 + ["2026-12-16"] * 2


def test_articles_shown_on_an_earlier_day_are_left_out(tmp_path):
    pages = {VISION["url"]: feed(*posts(12, 0)), COMPANY["url"]: feed()}
    monday = {a["link"] for a in topic(run(tmp_path, pages, today="2026-12-21"), "computer-vision")}
    tuesday = {a["link"] for a in topic(run(tmp_path, pages), "computer-vision")}
    assert len(tuesday) == 2 and not monday & tuesday


def test_running_again_the_same_day_keeps_the_same_articles(tmp_path):
    pages = {VISION["url"]: feed(*posts(12, 0)), COMPANY["url"]: feed()}
    assert topic(run(tmp_path, pages), "computer-vision") == topic(run(tmp_path, pages), "computer-vision")


def test_the_same_story_from_two_sources_appears_once(tmp_path):
    other = {**VISION, "name": "Other Blog", "url": "https://other.test/rss"}
    result = run(tmp_path, {
        VISION["url"]: feed(("Detecting Objects Fast", "https://vision.test/a", 0, "computer vision")),
        other["url"]: feed(("Detecting objects fast!", "https://other.test/b", 0, "computer vision")),
        COMPANY["url"]: feed(),
    }, [VISION, other, COMPANY])
    assert len(topic(result, "computer-vision")) == 1


def test_a_broken_source_is_named_and_the_rest_still_work(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(2, 0))})
    assert len(topic(result, "computer-vision")) == 2
    assert result["failed_sources"] == ["Company"]


def test_fails_when_every_source_is_broken(tmp_path):
    with pytest.raises(RuntimeError):
        run(tmp_path, {})


def test_general_sources_only_add_vision_articles_to_computer_vision(tmp_path):
    mixed = {**VISION, "filter": True}
    result = run(tmp_path, {
        mixed["url"]: feed(("Better object detection", "https://vision.test/a", 0, "Boxes in images"),
                           ("Quarterly tax advice", "https://vision.test/b", 0, "Spreadsheets")),
        COMPANY["url"]: feed(),
    }, [mixed, COMPANY])
    assert [a["title"] for a in topic(result, "computer-vision")] == ["Better object detection"]


def test_reads_sites_that_have_no_feed(tmp_path):
    page = {"name": "No Feed Inc", "topic": "company-research", "type": "page",
            "url": "https://nofeed.test/research", "links": r"/research/[^/]+$"}
    body = "<p>" + "We studied how models plan ahead in long tasks. " * 30 + "</p>"
    article = (f"<html><head><title>How models plan</title><meta property='og:title' content='How models plan'>"
               f"<meta property='article:published_time' content='2026-12-22'></head>"
               f"<body><article><h1>How models plan</h1>{body}</article></body></html>").encode()
    result = run(tmp_path, {
        VISION["url"]: feed(),
        page["url"]: b"<a href='/research/planning'>Read</a> <a href='/careers'>Jobs</a>",
        "https://nofeed.test/research/planning": article,
    }, [VISION, page])
    [found] = topic(result, "company-research")
    assert (found["title"], found["date"], found["link"]) == (
        "How models plan", "2026-12-22", "https://nofeed.test/research/planning")


def test_only_a_short_extract_of_each_article_is_saved(tmp_path):
    run(tmp_path, {VISION["url"]: feed(("Image study", "https://vision.test/a", 0, "vision words " * 2000)),
                   COMPANY["url"]: feed()})
    assert all(len(f.read_text()) < 2000 for f in tmp_path.rglob("*.json"))


def test_research_ranks_above_company_announcements(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(), COMPANY["url"]: feed(
        ("Opening an office in Canada", "https://company.test/a", 0, "We are hiring locally."),
        ("A new benchmark for reasoning models", "https://company.test/b", 1, "We evaluate long tasks."))})
    assert topic(result, "company-research")[0]["title"] == "A new benchmark for reasoning models"
