"""What the website saves about which model writes up the papers."""
import pytest

from scraper import request


@pytest.fixture
def site(tmp_path):
    (tmp_path / "data").mkdir()
    return tmp_path


def test_the_new_model_is_off_unless_the_reader_turns_it_on(site):
    assert request.uses_new_model(site) is False        # nothing saved yet
    request.save(site, "latest-company-research")
    assert request.uses_new_model(site) is False


def test_the_reader_can_turn_the_new_model_on_and_off_again(site):
    request.save(site, "latest-company-research", "yes")
    assert request.uses_new_model(site) is True
    assert request.read(site) == ["latest-company-research"]   # the topics still work
    request.save(site, "latest-company-research", "no")
    assert request.uses_new_model(site) is False
