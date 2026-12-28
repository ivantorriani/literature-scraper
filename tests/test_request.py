"""What the website saves: what the reader typed, and which model writes up the papers."""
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
