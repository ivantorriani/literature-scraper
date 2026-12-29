"""Finds sources for typed subjects, with the internet and the model replaced."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from scraper import request, subjects
from scraper.sources import ALWAYS, TOPICS, USUAL, feed

NOW = datetime(2026, 12, 22, 16, 0, tzinfo=timezone.utc)
KNOWN = {name: {**TOPICS[name], "own": [feed(name, f"https://{name}.test/rss")], "general": []}
         for name in ("robotics", "history-and-archaeology", *USUAL)}
ARTICLE = ("<html><body><article><p>" + "The bees are kept in the hive all winter. " * 40 + "</p></article></body></html>").encode()


def rss(*titles, age=1):
    day = (NOW - timedelta(days=age)).strftime("%a, %d %b %Y %H:%M:%S +0000")
    items = "".join(f"<item><title>{t}</title><link>https://read.test/{n}</link><description>This is the story of it and for you"
                    f"</description><pubDate>{day}</pubDate></item>" for n, t in enumerate(titles))
    return f"<rss version='2.0'><channel><title>x</title>{items}</channel></rss>".encode()


class Web:
    """Feedly lists three feeds, Google News names one site, and the other directory is down."""
    def __init__(self):
        self.asked = []
        self.pages = {
            "https://hive.test/feed": rss("Winter in the hive", "A new queen"),
            "https://old.test/feed": rss("Bees long ago", age=90),
            "https://spam.test/feed": rss("Buy a bee costume", "Buy shoes"),
            "https://paper.test": b"<html><head><link rel='alternate' type='application/rss+xml' href='/all.xml'></head></html>",
            "https://paper.test/all.xml": rss("Beekeeping returns to the city", "Mayor resigns", "Rain on Sunday"),
            "https://robotics.test/rss": rss("A robot walks"),
        }

    def __call__(self, url, patient=True):
        self.asked.append(url)
        if "feedly" in url:
            return json.dumps({"results": [{"title": name, "feedId": f"feed/{address}", "subscribers": 300} for name, address in [
                ("Hive", "https://hive.test/feed"), ("Old", "https://old.test/feed"), ("Spam", "https://spam.test/feed"),
                ("Inside", "http://169.254.169.254/feed"), ("Local", "http://localhost/feed")]]}).encode()
        if "news.google" in url:
            return b"<rss version='2.0'><channel><title>x</title><item><title>Bees - Paper</title><source url='https://paper.test'>Paper</source></item></channel></rss>"
        if "read.test" in url:
            return ARTICLE
        if url in self.pages:
            return self.pages[url]
        raise OSError("site is down")


def model(prompt, form):
    """Splits at "and", and keeps every headline that isn't an advert or about the mayor."""
    if "subjects" in form["properties"]:
        typed = json.loads(prompt.rsplit("The reader typed: ", 1)[1])
        return json.dumps({"subjects": [{"title": t, "searches": [t], "words": ["bees", "hive", "queen"]} for t in typed.split(" and ")]})
    lines = [line.split(". ", 1) for line in prompt.splitlines() if line[:1].isdigit() and ". " in line]
    return json.dumps({"about": [int(n) for n, title in lines if not title.startswith(("Buy", "Mayor", "Rain", "A robot"))]})


@pytest.fixture
def site(tmp_path):
    (tmp_path / "data").mkdir()
    return tmp_path


def topics(site, text, web=None, ask=model, now=NOW):
    request.save(site, text)
    return subjects.topics(site, web or Web(), ask, now, KNOWN)


def names(sources):
    return [source["name"] for source in sources]


def test_nothing_typed_means_the_usual_topics(site):
    assert set(topics(site, "")) == set(USUAL)


def test_the_title_of_a_known_topic_uses_its_sources_and_nothing_is_searched(site):
    web = Web()
    chosen = topics(site, "Robotics and history and archaeology", web)
    assert set(chosen) == {"robotics", "history-and-archaeology", ALWAYS} and not web.asked


def test_sources_are_found_for_a_new_subject(site):
    found = topics(site, "beekeeping, robotics")
    assert set(found) == {"beekeeping", "robotics", ALWAYS}
    assert names(found["beekeeping"]["own"]) == ["Hive"]            # not the old one, the adverts or addresses inside a network
    assert names(found["beekeeping"]["general"]) == ["paper.test"]  # its feed was found on its front page


def test_only_ordinary_websites_are_read(site):
    web = Web()
    topics(site, "beekeeping", web)
    assert not [url for url in web.asked if "169.254" in url or "localhost" in url]


def test_commas_separate_subjects_and_the_model_separates_the_rest(site):
    assert set(topics(site, "beekeeping, ancient rome and chess")) == {"beekeeping", "ancient-rome", "chess", ALWAYS}


def test_the_model_reads_sentences_whole(site):
    typed = "The best agent teams. For example, who should be on the team, and what goes wrong"
    asked = []

    def reads(prompt, form):
        if "subjects" in form["properties"]:
            asked.append(json.loads(prompt.rsplit("The reader typed: ", 1)[1]))
            return json.dumps({"subjects": [{"title": "beekeeping", "searches": ["beekeeping"], "words": ["bees"]}]})
        return model(prompt, form)
    assert set(topics(site, typed, ask=reads)) == {"beekeeping", ALWAYS} and asked == [typed]


def test_found_sources_are_used_again_until_the_text_changes_or_a_week_passes(site):
    def searched(text, now=NOW):
        web = Web()
        topics(site, text, web, now=now)
        return bool(web.asked)
    assert searched("beekeeping") and not searched("beekeeping") and searched("bee hives")
    assert not searched("bee hives", NOW + timedelta(days=6)) and searched("bee hives", NOW + timedelta(days=7))


def test_last_weeks_sources_are_kept_when_the_directories_are_down(site):
    def down(url, patient=True):
        raise OSError("no internet")
    topics(site, "beekeeping")
    later = topics(site, "beekeeping", down, now=NOW + timedelta(days=8))
    assert names(later["beekeeping"]["own"]) == ["Hive"]


def test_the_text_is_split_at_commas_when_the_model_is_not_there(site):
    def broken(prompt, form):
        raise OSError("Ollama is not running")
    assert set(topics(site, "beekeeping, chess", ask=broken)) == {"beekeeping", "chess", ALWAYS}
    assert names(topics(site, "beekeeping, chess")["beekeeping"]["own"]) == ["Hive"]  # and the model reads it the next night


def test_a_subject_without_sources_is_searched_for_again_the_next_night(site):
    def down(url, patient=True):
        raise OSError("no internet")
    assert not topics(site, "beekeeping", down)["beekeeping"]["own"]
    assert names(topics(site, "beekeeping", now=NOW + timedelta(days=1))["beekeeping"]["own"]) == ["Hive"]


def test_the_model_scores_each_headline_and_one_bad_answer_only_loses_its_own():
    articles = [{"title": f"Story {n}", "text": ""} for n in range(30)]
    answers = iter(["not json", json.dumps({"scores": [{"number": 1, "score": 3}, {"number": 2, "score": 1}, {"number": 3, "score": 2}]})])
    kept = subjects.judge({"title": "t", "asked": "t"}, articles, lambda prompt, form: next(answers))
    assert [a["title"] for a in kept] == ["Story 25", "Story 27"]


def test_subjects_there_was_no_time_for_are_found_the_next_night(site, monkeypatch):
    monkeypatch.setattr(subjects, "LONGEST", -1)
    assert not topics(site, "beekeeping")["beekeeping"]["own"]
    monkeypatch.undo()
    assert names(topics(site, "beekeeping", now=NOW + timedelta(days=1))["beekeeping"]["own"]) == ["Hive"]
