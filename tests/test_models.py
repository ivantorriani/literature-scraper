"""Checks what is kept of the models' answers, with Ollama replaced."""
import io
import json

import pytest

from scraper import models

GOOD = """BACKGROUND
People wait too long. Nobody had fixed it.

**MAIN IDEA**
It works like a queue with two doors.

## SPECIFICS:
It was 2.5 times faster on 1,000 tests. It also won 97 awards."""
FORM = json.dumps({"executive_summary": "It ran 2.5 times faster on 1000 tests.", "research_context": "Waiting was slow."})
OURS = """# Goal
People wait too long for a door.

# Context
Waiting was slow and nobody had fixed it. [stated: "queues were slow"]

Earlier work only measured one door. [inferred]

# Summary
They built a queue with two doors.

It ran 2.5 times faster on 1,000 tests.

A shop could copy the two doors. [inferred]

# Conclusion
Two doors beat one. [stated: “two doors were faster”]

It has only been tried indoors. [not stated]"""


@pytest.fixture
def ollama(monkeypatch):
    def use(*rewrites):
        answers, prompts = list(rewrites), []

        def post(path, body, timeout):
            if path == "pull":
                return {"status": "success"}
            prompts.append(body["prompt"])
            if body["model"] == models.MODELS["writer"]:
                return {"response": answers.pop(0)}
            if body["model"] == models.MODELS["summarizer"]:
                return {"response": OURS}
            return {"response": FORM if body.get("raw") else "A plain draft: 2.5 times faster on 1,000 tests."}
        monkeypatch.setattr(models, "_post", post)
        monkeypatch.setattr(models, "_download", lambda kind: None)
        return prompts
    return use


def test_the_rewrite_is_split_into_its_three_parts_and_invented_numbers_are_dropped(ollama):
    prompts = ollama(GOOD)
    parts = models.write_up("paper", "The opening words.", ["other.test: an extract"])
    assert parts == {"background": ["People wait too long. Nobody had fixed it."],
                     "idea": ["It works like a queue with two doors."],
                     "specifics": ["It was 2.5 times faster on 1,000 tests."]}
    assert all(words in prompts[-1] for words in ("Waiting was slow.", "The opening words.", "other.test: an extract"))


def test_an_incomplete_rewrite_is_tried_again(ollama):
    ollama("BACKGROUND\nOnly this.", GOOD)
    assert models.write_up("blog", "text", [])["idea"] == ["It works like a queue with two doors."]


def test_the_accurate_draft_is_kept_when_the_rewrite_keeps_failing(ollama):
    ollama("Sorry.", "Sorry.")
    parts = models.write_up("paper", "text", [])
    assert parts == {"background": ["Waiting was slow."], "idea": [], "specifics": ["It ran 2.5 times faster on 1000 tests."]}


def test_our_model_is_used_for_papers_when_it_is_asked_for_and_its_labels_are_dropped(ollama):
    prompts = ollama(GOOD)
    models.write_up("paper", "The opening words.", [], summarizer=True)
    notes = prompts[-1]
    assert "They built a queue with two doors." in notes     # the Summary and Conclusion are the work
    assert "People wait too long for a door." in notes       # the Goal and Context are the background
    assert "[stated:" not in notes and "[inferred]" not in notes and "[not stated]" not in notes
    assert "Write only the summary" in prompts[0]            # it was given the instructions it was trained with


def test_a_longer_write_up_is_asked_for_and_given_more_of_the_article(ollama):
    text = " ".join(f"word{n}" for n in range(3000))
    asked = {}
    for pages in models.LENGTHS:
        prompts = ollama(GOOD)
        models.write_up("paper", text, [], pages=pages)
        asked[pages] = prompts[-1]
        assert "{} to {} words in {}. Say how".format(*models.LENGTHS[pages]["specifics"]) in asked[pages]
    assert "word499" in asked[1] and "word500" not in asked[1]
    assert "word2999" in asked[2] and "word2999" in asked[3]


def test_a_short_article_gets_a_shorter_write_up_than_was_chosen(ollama):
    def asked(words, pages):
        prompts = ollama(GOOD)
        models.write_up("blog", "word " * words, [], pages=pages)
        return next(p for p, parts in models.LENGTHS.items() if "{} to {} words in {}. Say how".format(*parts["specifics"]) in prompts[-1])
    assert [asked(words, 3) for words in (100, 1200, 1500, 2000, 5000)] == [1, 1, 1.5, 2, 3]
    assert asked(100, 0.5) == 0.5 and asked(5000, 1) == 1


def test_our_model_is_left_alone_unless_it_is_asked_for(ollama):
    prompts = ollama(GOOD)
    models.write_up("paper", "The opening words.", [])
    assert "queue with two doors" not in prompts[-1]


def test_a_blog_post_never_goes_to_our_model(ollama):
    prompts = ollama(GOOD)
    models.write_up("blog", "The opening words.", [], summarizer=True)
    assert "queue with two doors" not in prompts[-1]


def test_the_usual_model_is_used_when_ours_fails(ollama, monkeypatch):
    prompts = ollama(GOOD)
    def broken(text):
        raise OSError("the download failed")
    monkeypatch.setattr(models, "_our_draft", broken)
    models.write_up("paper", "The opening words.", [], summarizer=True)
    assert "It ran 2.5 times faster on 1000 tests." in prompts[-1]


def test_our_model_is_not_installed_from_a_damaged_download(monkeypatch):
    class Answer(io.BytesIO):
        pass
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda url, timeout: Answer(
        b'{"models": [{"name": "qwen3.5:4b"}]}' if url.endswith("/tags") else b"half of it"))
    monkeypatch.setattr(models.subprocess, "run", lambda *a, **k: pytest.fail("a damaged model was installed"))
    with pytest.raises(RuntimeError, match="did not download correctly"):
        models._install_ours()
