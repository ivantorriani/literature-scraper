"""Runs the whole digest job with the internet and the models replaced, then checks the PDF and the Archive."""
import io
import json
import tempfile
from pathlib import Path
from urllib.parse import unquote

import pytest
from PIL import Image
from pypdf import PdfReader

from scraper import photos
from scraper.digest import build_digest, write_up_article

TODAY = "2026-12-22"
SENTENCE = "Zebra crossings confuse the detector in heavy rain. "


def make_digest(root, fetch, model):
    """Every step of the job, in the order GitHub runs them. A machine whose model fails leaves no write-up."""
    saved = json.loads((root / "data" / "articles.json").read_text())
    with tempfile.TemporaryDirectory() as folder:
        for a in saved["topics"][0]["articles"]:
            try:
                write_up_article(root, fetch, model, a["id"], folder)
            except RuntimeError:
                pass
        for file in Path(folder).iterdir():
            assert b"Zebra" not in file.read_bytes()
        build_digest(root, folder, fetch)


def article(n, kind="blog"):
    link = f"https://arxiv.org/abs/2612.0000{n}" if kind == "paper" else f"https://blog.test/{n}"
    return {"id": f"id{n}", "title": f"Article number {n}", "source": "Test Blog", "date": "2026-12-21",
            "link": link, "extract": "", "kind": kind}


def page(words=3000):
    return ("<html><body><article><h1>Heading</h1>" +
            "".join(f"<p>Trial {i}. {SENTENCE * 6}</p>" for i in range(words // 50)) + "</article></body></html>").encode()


def fake_model(kind, text, related):
    return {"background": ["Why it matters. " * 20], "idea": ["The idea in plain words."],
            "specifics": [f"A {kind} finding with σ and “quotes”.", "It matters a great deal. " * 40]}


def long_model(kind, text, related):
    return {part: ["This sentence is one of far too many. " * 100] * 5 for part in ("background", "idea", "specifics")}


@pytest.fixture
def site(tmp_path):
    (tmp_path / "data").mkdir()
    save(tmp_path, [article(1), article(2, "paper"), article(3)])
    return tmp_path


def save(root, articles, day=TODAY):
    (root / "data" / "articles.json").write_text(json.dumps({"date": day, "topics": [
        {"id": "computer-vision", "title": "Computer vision", "articles": articles}]}))


def commons(url, pool=60):
    """Wikimedia Commons: a search that finds `pool` photos, each a different size so they can be told apart."""
    if "api.php" in url:
        return json.dumps({"query": {"pages": [
            {"title": f"File:Star number {n} in 1941.jpg", "imageinfo": [
                {"thumburl": f"https://upload.wikimedia.org/{n}.jpg", "width": 1500, "height": 1000, "extmetadata": []}]}
            for n in range(pool)]}}).encode()
    if "Special:FilePath" in url:  # a famous photo: a little taller, so it is never the size of a Hollywood one
        name = unquote(url.split("Special:FilePath/")[1].split("?")[0])
        width, height = 400 + photos.names().index(name), 301
    else:
        width, height = 400 + int(url.split("/")[-1][:-4]), 300
    file = io.BytesIO()
    Image.new("RGB", (width, height), "red").save(file, "JPEG")
    return file.getvalue()


def fetch(url):
    return commons(url) if "wikimedia.org" in url else page()


def without_photos(url):
    if "wikimedia.org" in url:
        raise OSError("Commons is down")
    return page()


def pdf(root, day=TODAY):
    return PdfReader(root / "archive" / f"{day}.pdf")


def text(reader):
    return " ".join(" ".join(p.extract_text().split()) for p in reader.pages)


def photo_sizes(reader):
    return [image.image.size for p in reader.pages for image in p.images]


def test_digest_holds_every_article(site):
    make_digest(site, fetch, fake_model)
    words = text(pdf(site))
    assert all(f"Article number {n}" in words for n in (1, 2, 3))
    assert "Test Blog" in words and "2026-12-21" in words and "A paper finding" in words and "σ" in words


def test_background_comes_first_then_the_idea_then_the_specifics(site):
    make_digest(site, fetch, fake_model)
    words = PdfReader(site / "archive" / f"{TODAY}.pdf").pages[1].extract_text()
    places = [words.index(part) for part in ("Background and context", "Why it matters", "The main idea",
                                             "The idea in plain words", "The specifics", "A blog finding")]
    assert places == sorted(places)


def test_digest_links_to_each_original(site):
    make_digest(site, fetch, fake_model)
    links = [note.get_object()["/A"]["/URI"] for p in pdf(site).pages for note in p.get("/Annots", [])]
    assert "https://blog.test/1" in links


@pytest.mark.parametrize("model", [fake_model, long_model])
def test_each_write_up_takes_two_pages_at_most_and_ends_on_a_full_sentence(site, model):
    save(site, [article(1)])
    make_digest(site, fetch, model)
    assert 2 <= len(pdf(site).pages) <= 3  # the first is the photo page
    assert text(pdf(site)).strip().endswith(".")


def test_the_whole_pdf_keeps_within_the_chosen_pages(site, tmp_path):
    def make(most, model):
        (site / "data" / "articles.json").write_text(json.dumps({"date": TODAY, "pages": most, "topics": [
            {"id": "a", "title": "A", "articles": [article(n) for n in (1, 2, 3)]},
            {"id": "b", "title": "B", "articles": [article(n) for n in (4, 5)]}]}))
        folder = tmp_path / f"write-ups-{most}"
        for n in range(1, 6):
            write_up_article(site, fetch, model, f"id{n}", folder)
        build_digest(site, folder, fetch)
        [entry] = json.loads((site / "archive" / "index.json").read_text())
        return len(pdf(site).pages), [a["title"][-1] for a in entry["articles"]]
    assert make(15, long_model) == (15, ["1", "2", "3", "4", "5"])  # 3 pages each
    assert make(10, long_model) == (9, ["1", "2", "4"])             # the last of each topic are left out
    assert make(5, long_model) == (3, ["1"])


def test_every_article_has_its_own_photo_page_before_it(site):
    make_digest(site, fetch, fake_model)
    pages = pdf(site).pages
    photo_pages = [i for i, p in enumerate(pages) if len(p.images)]
    assert [" ".join(pages[i].extract_text().split()) for i in photo_pages] == [f"Article number {n}" for n in (1, 2, 3)]
    assert photo_pages[0] == 0 and all("Background and context" in pages[i + 1].extract_text() for i in photo_pages)
    assert len(set(photo_sizes(pdf(site)))) == 3


def test_photos_are_black_and_white_and_not_cropped(site):
    make_digest(site, fetch, fake_model)
    [first, *_] = [image.image for p in pdf(site).pages for image in p.images]
    assert first.mode == "L" and first.size[1] == 301 and first.size[0] >= 400


def test_photos_are_new_every_day_on_the_website_too(site):
    make_digest(site, fetch, fake_model)
    monday, front = set(photo_sizes(pdf(site))), Image.open(site / "photo.jpg").size
    save(site, [article(n) for n in (4, 5, 6)], "2026-12-23")
    make_digest(site, fetch, fake_model)
    tuesday = set(photo_sizes(pdf(site, "2026-12-23")))
    assert not monday & tuesday and front not in monday and Image.open(site / "photo.jpg").size not in {front} | tuesday


def test_famous_photos_not_yet_shown_come_first_then_those_shown_longest_ago(monkeypatch, tmp_path):
    (tmp_path / "famous.txt").write_text("# a note\nOne.jpg\nTwo two.jpg\nThree.jpg\n")
    monkeypatch.setattr(photos, "FAMOUS", tmp_path / "famous.txt")

    def picked(count, used):
        return [unquote(address.split("FilePath/")[1].split("?")[0]) for address, _ in photos.famous(commons, count, used)]
    every = [address for address, _ in photos.famous(commons, 3)]
    two = next(address for address in every if "Two" in address)
    assert sorted(picked(3, [])) == ["One.jpg", "Three.jpg", "Two two.jpg"]
    assert picked(3, [two])[-1] == "Two two.jpg"
    assert picked(1, [every[0], every[1], every[2]]) == picked(3, every)[:1]
    assert picked(3, every) == [unquote(a.split("FilePath/")[1].split("?")[0]) for a in every]


def test_every_famous_photo_is_listed_once():
    assert len(photos.names()) == len(set(photos.names())) >= 50
    assert all(name.lower().endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff")) for name in photos.names())


def test_photos_are_only_from_the_golden_age_of_hollywood():
    def found(title, dated=""):
        page = {"title": title, "imageinfo": [{"thumburl": title, "width": 1500, "height": 1000,
                                               "extmetadata": {"DateTimeOriginal": {"value": dated}}}]}
        return list(photos._search(lambda url: json.dumps({"query": {"pages": [page]}}).encode()))
    assert found("Gene Tierney.jpg", "<time>22 November 1944</time>") and found("Citizen Kane (1941).jpg", "2012-05-01")
    assert not found("Doc Savage 1975.jpg") and not found("The Bank 1915.jpg") and not found("Unknown actress.jpg")


def test_the_digest_is_still_made_when_the_photos_cannot_be_reached(site):
    (site / "photo.jpg").write_bytes(b"yesterday")
    make_digest(site, without_photos, fake_model)
    assert "A blog finding" in text(pdf(site)) and not photo_sizes(pdf(site))
    assert (site / "photo.jpg").read_bytes() == b"yesterday"


def test_archive_lists_days_newest_first(site):
    for day in ("2026-12-20", "2026-12-22", "2026-12-21"):
        save(site, [article(1)], day)
        make_digest(site, fetch, fake_model)
    index = json.loads((site / "archive" / "index.json").read_text())
    assert [entry["date"] for entry in index] == ["2026-12-22", "2026-12-21", "2026-12-20"]
    assert index[0]["file"] == "2026-12-22.pdf" and [a["title"] for a in index[0]["articles"]] == ["Article number 1"]


def test_the_archive_knows_the_page_each_article_starts_on(site):
    make_digest(site, fetch, long_model)
    [entry] = json.loads((site / "archive" / "index.json").read_text())
    pages = pdf(site).pages
    assert entry["articles"][0]["start"] == 1 and len(entry["articles"]) == 3
    for a in entry["articles"]:
        assert " ".join(pages[a["start"] - 1].extract_text().split()) == a["title"]  # its photo page


def picture(width, height=400):
    file = io.BytesIO()
    Image.new("RGB", (width, height), "blue").save(file, "PNG")
    return file.getvalue()


def test_the_archive_describes_each_article_and_shows_a_picture_from_it(site):
    text = "<p>" + SENTENCE * 40 + "</p>"
    def fetch_pages(url):
        if "wikimedia.org" in url:
            return commons(url)
        if url.endswith(".png"):
            return picture(90, 90) if "author" in url else picture(900)
        return {
            "https://blog.test/1": f"<body><img src='/menu.png'><article><img src='/author.png'><img src='/site-logo.png'>{text}"
                                   f"<img src='data:x' data-src='/chart.png'></article><div><img src='/other-post.png'></div></body>",
            "https://arxiv.org/html/2612.00002": f"<body><img src='/university.png'>{text}<figure><img src='2612.00002v1/f.png'></figure></body>",
            "https://blog.test/3": f"<body><article>{text}</article><div><img src='/other-post.png'></div></body>",
        }[url].encode()
    asked = []
    make_digest(site, lambda url: asked.append(url) or fetch_pages(url), fake_model)
    [entry] = json.loads((site / "archive" / "index.json").read_text())
    assert {a["about"] for a in entry["articles"]} == {"The idea in plain words."}
    assert [a["picture"] for a in entry["articles"]] == ["pictures/id1.jpg", "pictures/id2.jpg", None]
    assert "https://blog.test/chart.png" in asked and "https://arxiv.org/html/2612.00002v1/f.png" in asked
    assert not [url for url in asked if any(name in url for name in ("menu", "logo", "other-post", "university"))]
    assert max(Image.open(site / "archive" / "pictures" / "id1.jpg").size) == 320


def test_an_article_that_cannot_be_read_has_no_description_or_picture(site):
    make_digest(site, lambda url: 1 / 0 if "blog.test/1" in url else fetch(url), fake_model)
    first = json.loads((site / "archive" / "index.json").read_text())[0]["articles"][0]
    assert first["about"] == "" and first["picture"] is None


def test_the_model_is_given_the_pages_and_papers_an_article_refers_to(site):
    given = {}

    def model(kind, text, related):
        given[kind] = related
        return fake_model(kind, text, related)

    body = "<p>" + "We build on earlier work in several ways. " * 30 + "</p>"
    pages = {
        "https://blog.test/1": f"<article>{body}<p>As <a href='https://other.test/launch'>they announced</a>, and "
                               f"<a href='https://x.com/post'>posted</a>, it works.</p></article>",
        "https://other.test/launch": f"<article><p>The announcement explains the gap.</p>{body}</article>",
        "https://arxiv.org/html/2612.00002": f"<article>{body}<p>See <a href='#bib.bib7'>[7]</a> for more.</p></article>"
                                             "<ul><li id='bib.bib7'>Older. arXiv:2401.01234, 2024.</li></ul>",
    }

    def fetch_pages(url):
        if "id_list=2401.01234" in url:
            return (b"<feed xmlns='http://www.w3.org/2005/Atom'><entry><title>Older</title>"
                    b"<summary>What came before.</summary></entry></feed>")
        if "wikimedia.org" in url:
            return commons(url)
        if url in pages:
            return f"<html><body>{pages[url]}</body></html>".encode()
        raise OSError(url)

    save(site, [article(1), article(2, "paper")])
    make_digest(site, fetch_pages, model)
    assert len(given["blog"]) == 1 and "The announcement explains the gap." in given["blog"][0]
    assert given["paper"] == ["Earlier paper, Older: What came before."]


def test_an_article_that_cannot_be_read_is_still_listed_with_its_link(site):
    def broken(url):
        if "blog.test/1" in url:
            raise OSError("blocked")
        return fetch(url)
    make_digest(site, broken, fake_model)
    words = text(pdf(site))
    assert "Article number 1" in words and "could not be read" in words and "A blog finding" in words


def test_full_article_text_is_never_saved(site):
    make_digest(site, fetch, fake_model)
    assert "Zebra" not in text(pdf(site))
    assert not any(b"Zebra" in f.read_bytes() for f in site.rglob("*") if f.is_file())


def test_a_model_failure_does_not_lose_the_other_articles(site):
    def flaky(kind, text, related):
        if kind == "paper":
            raise RuntimeError("no write-up")
        return fake_model(kind, text, related)
    make_digest(site, fetch, flaky)
    words = text(pdf(site))
    assert "A blog finding" in words and "Article number 2" in words and "could not be read" in words


def test_no_digest_is_saved_when_nothing_could_be_written_up(site):
    def broken(url):
        raise OSError("blocked")
    with pytest.raises(RuntimeError):
        make_digest(site, broken, fake_model)
    assert not (site / "archive").exists()


def test_a_new_scrape_while_the_digest_is_made_does_not_break_it(site, tmp_path):
    before = tmp_path / "before.json"
    save(site, [article(1)])
    before.write_text((site / "data" / "articles.json").read_text())
    write_up_article(site, fetch, fake_model, "id1", tmp_path / "write-ups")
    save(site, [article(7)])
    build_digest(site, tmp_path / "write-ups", fetch, before)
    assert [a["title"] for a in json.loads((site / "archive" / "index.json").read_text())[0]["articles"]] == ["Article number 1"]
