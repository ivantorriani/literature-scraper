"""Runs the whole scrape job with the outside world replaced, then checks the article list it saves."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scraper import sources
from scraper.scrape import scrape

NOW = datetime(2026, 12, 22, 16, 0, tzinfo=timezone.utc)
TODAY = "2026-12-22"

VISION = sources.feed("Vision Blog", "https://vision.test/rss")
COMPANY = sources.feed("Company", "https://company.test/rss")
GENERAL = sources.feed("General News", "https://general.test/rss")


def subject(title, words, own, general=()):
    return {"title": title, "words": words, "own": own, "general": list(general)}


TOPICS = {  # the two usual ones, and one more
    "computer-vision": subject("Computer vision", "computer vision|object detection|segmentation|image", [VISION]),
    "latest-company-research": subject("Latest company research", "research|benchmark|model", [COMPANY]),
    "cooking": subject("Cooking", r"bread|recipe|bak\w+", [], [GENERAL]),
}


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


def run(root, pages, today=TODAY, topics=TOPICS, most=None):
    names = PICKED.get(root, sources.USUAL)
    scrape(root, web(pages), NOW, today, {name: topics[name] for name in topics if name in names or name == sources.ALWAYS}, most)
    return json.loads((root / "data" / "articles.json").read_text())


def topic(result, name):
    return next(t for t in result["topics"] if t["id"] == name)["articles"]


def with_sources(*own):
    return {**TOPICS, "computer-vision": {**TOPICS["computer-vision"], "own": list(own)}}


PICKED = {}


def pick(root, *names):
    PICKED[root] = names


def test_shows_ten_articles_for_each_topic(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(14, 0)), COMPANY["url"]: feed(*posts(14, 0, "company"))})
    assert [t["id"] for t in result["topics"]] == ["computer-vision", "latest-company-research"]
    assert len(topic(result, "computer-vision")) == 10
    assert len(topic(result, "latest-company-research")) == 10
    first = topic(result, "computer-vision")[0]
    assert (first["source"], first["date"]) == ("Vision Blog", "2026-12-22")
    assert first["link"].startswith("https://vision.test/")


def test_older_articles_are_ignored_when_there_are_enough_new_ones(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(5, 4), *posts(10, 0)), COMPANY["url"]: feed()})
    assert {a["date"] for a in topic(result, "computer-vision")} == {"2026-12-22"}


def test_looks_back_a_week_but_no_further_when_there_are_too_few(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(3, 0), *posts(2, 6), *posts(4, 9)), COMPANY["url"]: feed()})
    assert [a["date"] for a in topic(result, "computer-vision")] == ["2026-12-22"] * 3 + ["2026-12-16"] * 2


def test_articles_shown_on_an_earlier_day_are_left_out(tmp_path):
    pages = {VISION["url"]: feed(*posts(22, 0)), COMPANY["url"]: feed()}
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
    }, topics=with_sources(VISION, other))
    assert len(topic(result, "computer-vision")) == 1


def test_a_broken_source_is_named_and_the_rest_still_work(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(2, 0))})
    assert len(topic(result, "computer-vision")) == 2
    assert result["failed_sources"] == ["Company"]


def test_fails_when_every_source_is_broken(tmp_path):
    with pytest.raises(RuntimeError):
        run(tmp_path, {})


def test_general_sources_only_add_articles_about_the_topic(tmp_path):
    pick(tmp_path, "cooking")
    result = run(tmp_path, {GENERAL["url"]: feed(
        ("Better bread at home", "https://general.test/a", 0, "Flour and water"),
        ("Quarterly tax advice", "https://general.test/b", 0, "Spreadsheets"),
        ("A year in politics", "https://general.test/c", 0, "Their recipe for winning"))})
    assert [a["title"] for a in topic(result, "cooking")] == ["Better bread at home"]


def test_reads_sites_that_have_no_feed(tmp_path):
    page = sources.page("No Feed Inc", "https://nofeed.test/research", r"/research/[^/]+$")
    body = "<p>" + "We studied how models plan ahead in long tasks. " * 30 + "</p>"
    article = (f"<html><head><title>How models plan</title><meta property='og:title' content='How models plan'>"
               f"<meta property='article:published_time' content='2026-12-22'></head>"
               f"<body><article><h1>How models plan</h1>{body}</article></body></html>").encode()
    result = run(tmp_path, {
        COMPANY["url"]: feed(),
        page["url"]: b"<a href='/research/planning'>Read</a> <a href='/careers'>Jobs</a>",
        "https://nofeed.test/research/planning": article,
    }, topics=with_sources(page))
    [found] = topic(result, "computer-vision")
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
    assert topic(result, "latest-company-research")[0]["title"] == "A new benchmark for reasoning models"


# --- With picked topics ---

def test_only_the_picked_topics_are_gathered(tmp_path):
    pick(tmp_path, "cooking")
    pages = {GENERAL["url"]: feed(("Bread recipes", "https://general.test/a", 0, "")), COMPANY["url"]: feed()}
    result = run(tmp_path, pages)
    assert [t["title"] for t in result["topics"]] == ["Latest company research", "Cooking"]
    assert result["failed_sources"] == []


def test_company_research_is_always_included_even_with_many_topics(tmp_path):
    names = [f"t{n}" for n in range(19)]
    own = {name: sources.feed(name, f"https://{name}.test/rss") for name in names}
    pick(tmp_path, *names)
    result = run(tmp_path, {COMPANY["url"]: feed(*posts(9, 0, "company")),
                            **{own[name]["url"]: feed(*posts(5, 0, name)) for name in names}},
                 topics={**TOPICS, **{name: subject(name, "image", [own[name]]) for name in names}})
    assert len(topic(result, "latest-company-research")) == 3
    assert sum(len(t["articles"]) for t in result["topics"]) == 20


def test_company_research_looks_back_a_month_when_the_week_was_quiet(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(), COMPANY["url"]: feed(*posts(3, 20, "company"))})
    assert len(topic(result, "latest-company-research")) == 3


def test_twenty_articles_are_shared_evenly_between_the_topics(tmp_path):
    names = [f"t{n}" for n in range(3)]
    own = {name: sources.feed(name, f"https://{name}.test/rss") for name in names}
    pick(tmp_path, *names)
    result = run(tmp_path, {own[name]["url"]: feed(*posts(15, 0, name)) for name in names},
                 topics={name: subject(name, "image", [own[name]]) for name in names})
    assert [len(t["articles"]) for t in result["topics"]] == [7, 7, 6]


@pytest.mark.parametrize("most, articles", [(5, 2), (10, 5), (20, 10), (40, 20), (45, 20)])
def test_only_as_many_articles_are_chosen_as_fit_in_the_pdf(tmp_path, most, articles):
    pick(tmp_path, "computer-vision", "cooking")
    result = run(tmp_path, {VISION["url"]: feed(*posts(30, 0)), COMPANY["url"]: feed(*posts(30, 0, "company")), GENERAL["url"]: feed(
        *[(f"Bread recipe {i}", f"https://general.test/{i}", 0, "baking") for i in range(30)])}, most=most)
    assert sum(len(t["articles"]) for t in result["topics"]) == articles and result["pages"] == most
    assert topic(result, "latest-company-research") and topic(result, "computer-vision")


def test_places_a_quiet_topic_cannot_fill_go_to_the_others(tmp_path):
    result = run(tmp_path, {VISION["url"]: feed(*posts(30, 0)), COMPANY["url"]: feed(*posts(3, 0, "company"))})
    assert len(topic(result, "latest-company-research")) == 3 and len(topic(result, "computer-vision")) == 17


def test_an_article_is_shown_under_one_topic_only(tmp_path):
    pick(tmp_path, "computer-vision", "cooking")
    story = feed(("Image recognition for bread recipes", "https://vision.test/a", 0, ""))
    result = run(tmp_path, {VISION["url"]: story, GENERAL["url"]: story})
    assert sum(len(t["articles"]) for t in result["topics"]) == 1


def judged(judge):
    return {**TOPICS, "cooking": {**TOPICS["cooking"], "judge": judge}}


STEW = ("How to make a stew without a recipe", "https://general.test/a", 20, "")
CRUMBS = ("Bread and circuses: a week in politics", "https://general.test/b", 0, "")


def test_the_model_decides_which_headlines_are_about_a_typed_subject_and_they_can_be_a_month_old(tmp_path):
    pick(tmp_path, "cooking")
    result = run(tmp_path, {GENERAL["url"]: feed(STEW, CRUMBS), COMPANY["url"]: feed()},
                 topics=judged(lambda articles: [a for a in articles if "politics" not in a["title"]]))
    assert [a["title"] for a in topic(result, "cooking")] == [STEW[0]]


def test_without_the_model_only_headlines_with_several_of_the_words_are_kept(tmp_path):
    def broken(articles):
        raise OSError("Ollama is not running")
    pick(tmp_path, "cooking")
    good = ("Baking bread: an easy recipe", "https://general.test/c", 0, "")
    result = run(tmp_path, {GENERAL["url"]: feed(CRUMBS, good), COMPANY["url"]: feed()}, topics=judged(broken))
    assert [a["title"] for a in topic(result, "cooking")] == [good[0]]


def test_a_subject_without_any_sources_is_named(tmp_path):
    pick(tmp_path, "cooking")
    nothing = {**TOPICS, "cooking": subject("Cooking", "bread", [])}
    assert run(tmp_path, {COMPANY["url"]: feed(*posts(3, 0, "company"))}, topics=nothing)["without_sources"] == ["Cooking"]


def test_every_topic_has_sources_of_its_own_and_valid_words():
    for topic in sources.TOPICS.values():
        assert topic["own"], topic["title"]
        re.compile(topic["words"])
