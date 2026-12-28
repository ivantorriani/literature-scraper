"""What the website saves: what the reader typed, which model writes up the papers, and how long the write-ups are."""
import json
import re
from pathlib import Path

import pytest

from scraper import models, request


@pytest.fixture
def site(tmp_path):
    (tmp_path / "data").mkdir()
    return tmp_path


def test_what_was_typed_is_kept_until_it_changes(site):
    assert request.read(site) == ""
    request.save(site, "  ancient Rome,\n beekeeping  ")
    assert request.read(site) == "ancient Rome, beekeeping"
    request.save(site, "x" * 5000)
    assert len(request.read(site)) == 300
    request.save(site, "")
    assert request.read(site) == ""


def test_the_new_model_is_off_unless_the_reader_turns_it_on(site):
    assert request.uses_new_model(site) is False        # nothing saved yet
    request.save(site, "space")
    assert request.uses_new_model(site) is False


def test_the_reader_can_turn_the_new_model_on_and_off_again(site):
    request.save(site, "space", "yes")
    assert request.uses_new_model(site) is True and request.read(site) == "space"
    request.save(site, "space", "no")
    assert request.uses_new_model(site) is False


def test_each_write_up_is_one_page_until_the_reader_slides_the_length(site):
    assert request.pages(site) == 1                     # nothing saved yet
    (site / "data" / "request.json").write_text('{"text": "space", "new_model": true}')
    assert request.pages(site) == 1                     # saved before there was a slider
    request.save(site, "space", "yes", "3")
    assert request.pages(site) == 3 and request.uses_new_model(site) is True
    request.save(site, "space", "yes", "0.5")
    assert request.pages(site) == 0.5
    request.save(site, "space", "yes", "500")
    assert request.pages(site) == 1


def test_the_website_and_the_models_know_the_same_lengths():
    page = (Path(__file__).parent.parent / "site" / "app.js").read_text()
    assert json.loads(re.search(r"const PAGES = (\[.*?\]);", page).group(1)) == request.PAGES
    assert [float(pages) for pages in request.PAGES] == list(models.LENGTHS)
