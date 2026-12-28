"""What the website saves: what the reader typed, which model writes up the papers, and how long the PDF can be."""
import json
import re
from pathlib import Path

import pytest

from scraper import request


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


def test_the_pdf_has_room_for_everything_until_the_reader_slides_the_length(site):
    assert request.pages(site) == 45                    # nothing saved yet
    (site / "data" / "request.json").write_text('{"text": "space", "new_model": true, "pages": "2.5"}')
    assert request.pages(site) == 45                    # saved when the slider still meant something else
    request.save(site, "space", "yes", "10")
    assert request.pages(site) == 10 and request.uses_new_model(site) is True
    request.save(site, "space", "yes", "500")
    assert request.pages(site) == 45


def test_the_website_knows_the_same_lengths():
    page = Path(__file__).parent.parent / "site"
    assert json.loads(re.search(r"const PAGES = (\[.*?\]);", (page / "app.js").read_text()).group(1)) == request.PAGES
    assert f'max="{len(request.PAGES) - 1}"' in (page / "index.html").read_text()
