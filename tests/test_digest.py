"""Runs the whole digest job with the internet and the models replaced, then checks the PDF and the Archive."""
import json
import tempfile
from pathlib import Path

import pytest
from pypdf import PdfReader

from scraper.digest import build_digest, summarize_article

TODAY = "2026-12-22"
SENTENCE = "Zebra crossings confuse the detector in heavy rain. "


def make_digest(root, fetch, model, ids, today):
    """Both steps of the job, in the order GitHub runs them. A machine whose model fails leaves no summary."""
    with tempfile.TemporaryDirectory() as folder:
        for i in ids:
            try:
                summarize_article(root, fetch, model, i, folder)
            except RuntimeError:
                pass
        for file in Path(folder).iterdir():
            assert "Zebra" not in file.read_text()
        build_digest(root, ids, folder, today)


def article(n, kind="blog"):
    link = f"https://arxiv.org/abs/2612.0000{n}" if kind == "paper" else f"https://blog.test/{n}"
    return {"id": f"id{n}", "title": f"Article number {n}", "source": "Test Blog", "date": "2026-12-21",
            "link": link, "extract": "", "kind": kind}


def page(words=3000):
    return ("<html><body><article><h1>Heading</h1>" +
            "".join(f"<p>Trial {i}. {SENTENCE * 6}</p>" for i in range(words // 50)) + "</article></body></html>").encode()


def fake_model(kind, text):
    return [f"A {kind} finding with σ and “quotes”.", "It matters a great deal. " * 80]


def long_model(kind, text):
    return ["This sentence is one of far too many. " * 100] * 5


@pytest.fixture
def site(tmp_path):
    (tmp_path / "data").mkdir()
    save(tmp_path, [article(1), article(2, "paper"), article(3)])
    return tmp_path


def save(root, articles):
    (root / "data" / "articles.json").write_text(json.dumps({"date": TODAY, "topics": [
        {"id": "computer-vision", "title": "Computer vision", "articles": articles}]}))


def fetch(url):
    return page()


def pdf(root, day=TODAY):
    return PdfReader(root / "archive" / f"{day}.pdf")


def text(reader):
    return " ".join(" ".join(p.extract_text().split()) for p in reader.pages)


def test_digest_holds_only_the_chosen_articles(site):
    make_digest(site, fetch, fake_model, ["id1", "id2"], TODAY)
    words = text(pdf(site))
    assert "Article number 1" in words and "Article number 2" in words and "Article number 3" not in words
    assert "Test Blog" in words and "2026-12-21" in words and "A paper finding" in words and "σ" in words


def test_digest_links_to_each_original(site):
    make_digest(site, fetch, fake_model, ["id1"], TODAY)
    links = [note.get_object()["/A"]["/URI"] for p in pdf(site).pages for note in p.get("/Annots", [])]
    assert "https://blog.test/1" in links


@pytest.mark.parametrize("model", [fake_model, long_model])
def test_each_summary_takes_two_pages_at_most_and_ends_on_a_full_sentence(site, model):
    make_digest(site, fetch, model, ["id1"], TODAY)
    assert 1 <= len(pdf(site).pages) <= 2
    assert text(pdf(site)).strip().endswith(".")


def test_archive_lists_days_newest_first(site):
    for day in ("2026-12-20", "2026-12-22", "2026-12-21"):
        make_digest(site, fetch, fake_model, ["id1"], day)
    index = json.loads((site / "archive" / "index.json").read_text())
    assert [entry["date"] for entry in index] == ["2026-12-22", "2026-12-21", "2026-12-20"]
    assert index[0]["file"] == "2026-12-22.pdf" and index[0]["titles"] == ["Article number 1"]


def test_a_second_digest_replaces_the_first_that_day(site):
    make_digest(site, fetch, fake_model, ["id1"], TODAY)
    make_digest(site, fetch, fake_model, ["id3"], TODAY)
    index = json.loads((site / "archive" / "index.json").read_text())
    assert len(index) == 1 and index[0]["titles"] == ["Article number 3"]


def test_an_article_that_cannot_be_read_is_still_listed_with_its_link(site):
    def broken(url):
        if "blog.test/1" in url:
            raise OSError("blocked")
        return page()
    make_digest(site, broken, fake_model, ["id1", "id3"], TODAY)
    words = text(pdf(site))
    assert "Article number 1" in words and "could not be read" in words and "A blog finding" in words


def test_full_article_text_is_never_saved(site):
    make_digest(site, fetch, fake_model, ["id1", "id2"], TODAY)
    assert "Zebra" not in text(pdf(site))
    assert not any(b"Zebra" in f.read_bytes() for f in site.rglob("*") if f.is_file())


def test_a_model_failure_does_not_lose_the_other_articles(site):
    def flaky(kind, text):
        if kind == "paper":
            raise RuntimeError("no summary")
        return fake_model(kind, text)
    make_digest(site, fetch, flaky, ["id1", "id2"], TODAY)
    words = text(pdf(site))
    assert "A blog finding" in words and "Article number 2" in words and "could not be read" in words


def test_no_digest_is_saved_when_nothing_could_be_summarized(site):
    def broken(url):
        raise OSError("blocked")
    with pytest.raises(RuntimeError):
        make_digest(site, broken, fake_model, ["id1"], TODAY)
    assert not (site / "archive").exists()


def test_a_new_scrape_while_the_digest_is_made_does_not_break_it(site, tmp_path):
    before = tmp_path / "before.json"
    before.write_text((site / "data" / "articles.json").read_text())
    summarize_article(site, fetch, fake_model, "id1", tmp_path / "summaries")
    save(site, [article(7)])
    build_digest(site, ["id1"], tmp_path / "summaries", TODAY, before)
    assert json.loads((site / "archive" / "index.json").read_text())[0]["titles"] == ["Article number 1"]


def test_unknown_articles_are_refused(site):
    with pytest.raises(ValueError):
        make_digest(site, fetch, fake_model, ["nope"], TODAY)
