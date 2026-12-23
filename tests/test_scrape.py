"""Runs the whole scrape job with the outside world replaced, then checks the article list it saves."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from scraper import request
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


def run(root, pages, sources=(VISION, COMPANY), today=TODAY, ask=None):
    scrape(root, web(pages), NOW, today, list(sources), ask)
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


# --- With a request ---

OTHER = {"name": "Other", "topic": "other", "type": "feed", "url": "https://other.test/rss"}
AUDIO = ("Cloning a voice in seconds", "https://other.test/a", 0, "Speech synthesis from a short recording.")
PAGES = {VISION["url"]: feed(*posts(12, 0)), COMPANY["url"]: feed(("Speech models get faster", "https://company.test/s", 3, "")),
         OTHER["url"]: feed(AUDIO, ("Bread recipes", "https://other.test/b", 0, "Flour and water."))}


def asked(root, text, pages=PAGES, model=lambda text: ["speech synthesis", "speech model"], **more):
    (root / "data").mkdir(exist_ok=True)
    request.save(root, text)
    return run(root, pages, [VISION, COMPANY, OTHER], ask=model, **more)


def test_a_request_gives_one_list_of_matching_articles_from_all_sources(tmp_path):
    result = asked(tmp_path, "I want to hear about making computers talk")
    assert [t["id"] for t in result["topics"]] == ["request"]
    assert {a["title"] for a in topic(result, "request")} == {"Cloning a voice in seconds", "Speech models get faster"}
    assert result["searched_for"] == ["speech synthesis", "speech model"]


def test_a_request_gives_ten_articles_at_most(tmp_path):
    assert len(topic(asked(tmp_path, "segmentation", model=lambda text: ["image segmentation"]), "request")) == 10


def test_an_empty_request_gives_the_usual_topics_and_uses_no_model(tmp_path):
    def model(text):
        raise AssertionError("not needed")
    result = asked(tmp_path, "  ", model=model)
    assert [t["id"] for t in result["topics"]] == ["computer-vision", "company-research"]
    assert "Other" not in result["failed_sources"]


def test_a_request_is_used_every_day_until_it_changes(tmp_path):
    asked(tmp_path, "speech")
    pages = {**PAGES, OTHER["url"]: feed(("Speech synthesis again", "https://other.test/c", 0, ""))}
    result = run(tmp_path, pages, [VISION, COMPANY, OTHER], "2026-12-23", lambda text: ["speech synthesis"])
    assert [a["title"] for a in topic(result, "request")] == ["Speech synthesis again"]


def test_the_usual_topics_come_with_a_note_when_nothing_matches(tmp_path):
    result = asked(tmp_path, "medieval pottery", model=lambda text: ["medieval pottery"])
    assert [t["id"] for t in result["topics"]] == ["computer-vision", "company-research"] and result["note"]


def test_the_readers_own_words_are_used_when_the_model_fails(tmp_path):
    def model(text):
        raise OSError("no model")
    result = asked(tmp_path, "I'd like something about speech please", model=model)
    assert result["searched_for"] == ["speech"] and len(topic(result, "request")) == 2


def test_subjects_the_reader_does_not_want_are_left_out(tmp_path):
    result = asked(tmp_path, "speech but no cloning", model=lambda text: ["- Speech synthesis", "speech model", "NOT cloning"])
    assert [a["title"] for a in topic(result, "request")] == ["Speech models get faster"]
    result = asked(tmp_path, "nothing about speech", model=lambda text: ["NOT speech"])
    assert [t["id"] for t in result["topics"]] == ["computer-vision", "company-research"]
    assert topic(result, "company-research") == []


def test_a_request_searches_all_of_arxiv(tmp_path):
    arxiv = {"name": "arXiv", "topic": "computer-vision", "type": "arxiv", "url": "https://export.arxiv.org/api/query?cs.CV"}
    seen = []

    def fetch(url):
        seen.append(url)
        return feed(AUDIO)
    (tmp_path / "data").mkdir()
    request.save(tmp_path, "speech")
    scrape(tmp_path, fetch, NOW, TODAY, [arxiv], lambda text: ["speech synthesis"])
    assert len(seen) == 1 and "all%3A%22speech%20synthesis%22" in seen[0]


def test_every_subject_in_a_request_gets_a_place(tmp_path):
    many = [(f"Speech synthesis {i}", f"https://other.test/s{i}", 0, "speech synthesis, speech model") for i in range(20)]
    pages = {**PAGES, OTHER["url"]: feed(*many, ("A walking robot", "https://other.test/r", 1, ""))}
    result = asked(tmp_path, "speech and robots", pages, lambda text: ["speech synthesis", "speech model", "walking robot"])
    assert "A walking robot" in {a["title"] for a in topic(result, "request")}
