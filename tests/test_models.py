"""Checks what is kept of the models' answers, with Ollama replaced."""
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
