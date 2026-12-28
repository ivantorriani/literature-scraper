"""The digest job: write up every article, then put them in one PDF in the Archive.

archive/index.json describes each article and holds the page it starts on, so the Archive can cut articles out of the PDF in the browser.
"""
import io
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import feedparser
import lxml.html
import trafilatura
from fpdf import FPDF
from pypdf import PdfReader

from . import photos, pictures
from .web import fetch as fetch_from_web

FONTS = Path(__file__).parent / "fonts"
UNREADABLE = "This article could not be read automatically. Use the link above to open it."
# The parts of a write-up, with the most words each may have. Together they fit on 2 printed pages.
PARTS = [("background", "Background and context", 230), ("idea", "The main idea", 200),
         ("specifics", "The specifics", 310)]
RELATED = 3  # pages to read for the background, and the same number of cited papers
RELATED_WORDS = 130  # from each
NOT_ARTICLES = r"(^|\.)(x|twitter|facebook|linkedin|youtube|youtu|instagram|reddit|discord|t|bsky|threads)\.\w+$"
PHOTO_BOX = 130  # mm


def write_up_article(root, fetch, model, article_id, folder):
    """Write up one article and save the result, or the fact that it couldn't be read, in `folder`.

    A small picture from the article is saved next to it, if it has one.

    model(kind, text, related) returns {"background": [paragraphs], "idea": [...], "specifics": [...]}.
    kind is "paper" or "blog". `related` holds extracts from pages the article refers to.
    If the model itself fails, this raises, so the job can be tried again.
    """
    article = next(a for a in _articles(_load(Path(root) / "data" / "articles.json")) if a["id"] == article_id)
    print(f"Writing up: {article['title']}", flush=True)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        text, page = _full_text(article, fetch)
    except Exception as error:
        print(f"  could not read it: {type(error).__name__}: {error}", file=sys.stderr)
        parts = None
    else:
        related = _related(article, page, fetch)
        print(f"  {len(text.split())} words, and {len(related)} related pages", flush=True)
        parts = model(article["kind"], text, related)
        parts = {name: _limit(parts.get(name) or [], most) for name, _, most in PARTS}
        if not any(parts.values()):
            raise ValueError("the write-up was empty")
        picture = page and pictures.from_article(_web_address(article), page, fetch)
        if picture:
            (folder / f"{article_id}.jpg").write_bytes(picture)
    (folder / f"{article_id}.json").write_text(json.dumps(parts, ensure_ascii=False))


def build_digest(root, folder, fetch, articles=None):
    """Make the day's PDF from the write-ups in `folder`, choose its photos, and add it to the Archive.

    `articles` is the articles file the write-ups were made from, in case a newer scrape has replaced it since.
    """
    data = Path(root) / "data"
    digest = _load(articles or data / "articles.json")
    chosen = _articles(digest)
    for article in chosen:
        file = Path(folder) / f"{article['id']}.json"
        article["parts"] = _load(file) if file.exists() else None
    if not any(article["parts"] for article in chosen):
        raise RuntimeError("None of the articles could be written up.")
    if digest.get("pages"):
        _keep_within(digest["pages"], digest["topics"])
        chosen = _articles(digest)

    used_file = data / "photos.json"
    used = _load(used_file) if used_file.exists() else []
    front = photos.choose(fetch, 1, used)  # for the website
    if front:
        (Path(root) / "photo.jpg").write_bytes(front[0][1])
    found = photos.famous(fetch, len(chosen), used)  # for the PDF
    shown = [address for address, _ in front + found]
    if shown:  # the latest go to the end, so that the oldest come round again first
        _save(used_file, [address for address in used if address not in shown] + shown)
    for article, (address, _) in zip(chosen, found):
        article["photo"] = address
    archive = Path(root) / "archive"
    (archive / "pictures").mkdir(parents=True, exist_ok=True)
    today = digest["date"]
    starts = _write_pdf(archive / f"{today}.pdf", chosen, dict(found), today)
    index_file = archive / "index.json"
    index = [entry for entry in _load(index_file) if entry["date"] != today] if index_file.exists() else []
    index.append({"date": today, "file": f"{today}.pdf", "articles": [
        {"title": a["title"], "about": _about(a["parts"]), "picture": _keep_picture(archive, folder, a["id"]), "start": start}
        for a, start in zip(chosen, starts)]})
    index.sort(key=lambda entry: entry["date"], reverse=True)
    _save(index_file, index)
    _save(data / "digest.json", digest)


def _keep_within(most, topics):
    """Leave out articles until the PDF has at most `most` pages: each time the last of the topic with
    the most articles. What the reader typed comes first, so when topics are even the later one gives way."""
    length = {article["id"]: _pages(article) for topic in topics for article in topic["articles"]}
    while sum(length[article["id"]] for topic in topics for article in topic["articles"]) > most:
        max(reversed(topics), key=lambda topic: len(topic["articles"]))["articles"].pop()


def _pages(article):
    """How many pages the article takes in the PDF, with its photo page."""
    file = io.BytesIO()
    _write_pdf(file, [article], {}, "")
    return len(PdfReader(file).pages)


def _about(parts):
    """What the article is about in one sentence: the first of its main idea."""
    return _sentences(parts["idea"][0])[0] if parts and parts["idea"] else ""


def _keep_picture(archive, folder, article_id):
    """Put the article's picture in the Archive. Returns its place there, or None if it has none."""
    picture, place = Path(folder) / f"{article_id}.jpg", f"pictures/{article_id}.jpg"
    if not picture.exists():
        return None
    (archive / place).write_bytes(picture.read_bytes())
    return place


def _load(path):
    return json.loads(Path(path).read_text())


def _save(path, value):
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def _articles(saved):
    return [article for topic in saved["topics"] for article in topic["articles"]]


def _web_address(article):
    """Where the whole article can be read as a web page."""
    return article["link"].replace("/abs/", "/html/") if article["kind"] == "paper" else article["link"]


def _full_text(article, fetch):
    """The article's words, and its web page if it has one. Used for the write-up, never saved."""
    page = None
    if article["kind"] == "paper":
        try:
            page = fetch(_web_address(article))
            text = _from_page(page)
        except Exception:  # not every paper has a web version
            page = None
            pdf = PdfReader(io.BytesIO(fetch(article["link"].replace("/abs/", "/pdf/"))))
            text = "\n".join(page.extract_text() for page in pdf.pages)
        text = re.split(r"\n\W*(?:\d+\.?\s*)?(?:References|Bibliography|Acknowledge?ments?)\W*\n", text, flags=re.I)[0]
    else:
        page = fetch(article["link"])
        text = _from_page(page)
    if len(text.split()) < 80:
        raise ValueError("too little text on the page")
    return text, page


def _related(article, page, fetch):
    """Short extracts from pages and papers the article refers to. Used for the background, never saved."""
    if not page:
        return []
    try:
        links, papers = _references(article, page)
    except Exception as error:
        print(f"  could not read its links: {type(error).__name__}: {error}", file=sys.stderr)
        return []
    found = []
    for link in links[:RELATED * 2]:
        if len(found) == RELATED:
            break
        try:
            found.append(f"{urlsplit(link).netloc}: {_start(_from_page(fetch(link)))}")
        except Exception:  # a page that can't be read only means less background
            continue
    if papers:
        try:
            answer = feedparser.parse(fetch(
                f"https://export.arxiv.org/api/query?max_results={RELATED}&id_list={','.join(papers[:RELATED])}"))
            found += [f"Earlier paper, {_start(e.title)}: {_start(e.summary)}" for e in answer.entries if e.get("summary")]
        except Exception as error:
            print(f"  could not read the papers it cites: {type(error).__name__}: {error}", file=sys.stderr)
    return found


def _references(article, page):
    """(web addresses, arXiv numbers) the article refers to, in the order it mentions them."""
    page = page.decode("utf-8", "replace")
    own = article["link"].rsplit("/", 1)[1]
    links, papers = [], []
    # Only links in the article's own text, not in menus.
    text = trafilatura.extract(page, include_links=True, include_tables=False, include_comments=False) or ""
    for link in re.findall(r"\]\((https?://[^)\s#]+)", text):
        paper = re.search(r"arxiv\.org/\w+/(\d{4}\.\d{4,5})", link)
        if paper:
            papers.append(paper.group(1))
        elif not re.search(NOT_ARTICLES, urlsplit(link).netloc) and "arxiv.org" not in link \
                and link.rstrip("/") != article["link"].rstrip("/") and urlsplit(link).path.strip("/"):
            links.append(link)
    if article["kind"] == "paper":  # arXiv pages point to a numbered list of references
        tree = lxml.html.fromstring(page)
        for number in dict.fromkeys(re.findall(r"#(bib\.bib\d+)\b", page)):
            for entry in tree.xpath("//*[@id=$id]", id=number):
                papers += re.findall(r"arxiv[^\d]{0,12}(\d{4}\.\d{4,5})", lxml.html.tostring(entry).decode(), re.I)
    return list(dict.fromkeys(links)), [p for p in dict.fromkeys(papers) if not own.startswith(p)]


def _start(text):
    return " ".join(text.split()[:RELATED_WORDS])


def _from_page(html):
    text = trafilatura.extract(html.decode("utf-8", "replace"), include_tables=False, include_comments=False)
    if not text or len(text.split()) < 80:
        raise ValueError("no article text on the page")
    return text


def _sentences(paragraph):
    return re.split(r"(?<=[.!?])\s+", paragraph.strip())


def _limit(paragraphs, most):
    """Drop whole sentences from the end until there are at most `most` words."""
    kept, room = [], most
    for paragraph in paragraphs:
        sentences = []
        for sentence in _sentences(paragraph):
            room -= len(sentence.split())
            if room < 0:
                break
            sentences.append(sentence)
        if sentences:
            kept.append(" ".join(sentences))
        if room < 0:
            break
    return kept


def _write_pdf(path, articles, pictures, today):
    """Write the PDF and return the page each article starts on, counting from 1."""
    pdf = FPDF(format="A4")
    pdf.set_margins(22, 20)
    pdf.set_auto_page_break(True, 18)
    pdf.set_title(f"Digest {today}")
    pdf.add_font("Serif", "", FONTS / "DejaVuSerif.ttf")
    pdf.add_font("Serif", "B", FONTS / "DejaVuSerif-Bold.ttf")

    def write(text, size, height, style="", gap=0, **more):
        pdf.set_font("Serif", style, size)
        pdf.multi_cell(0, height, text, align="L", new_x="LMARGIN", new_y="NEXT", **more)
        pdf.ln(gap)

    starts = []
    for article in articles:
        starts.append(pdf.page_no() + 1)
        _photo_page(pdf, article["title"], pictures.get(article.get("photo")))
        pdf.add_page()
        write(article["title"], 15, 7, "B", 2)
        write(f"{article['source']}  ·  {article['date']}", 9, 5)
        write(article["link"], 9, 5, gap=4, link=article["link"])
        if not article["parts"]:
            write(UNREADABLE, 10, 5.4)
            continue
        for name, heading, _ in PARTS:
            if article["parts"][name]:
                write(heading, 11.5, 6.5, "B", 1)
                for paragraph in article["parts"][name]:
                    write(paragraph, 10, 5.4, gap=2)
                pdf.ln(1.5)
    pdf.output(path)
    return starts


def _photo_page(pdf, title, picture):
    """The title above a photo in the middle of an otherwise empty page."""
    pdf.add_page()
    pdf.set_font("Serif", "B", 15)
    top = pdf.h / 2
    if picture:
        width, height = photos.size(picture)
        scale = PHOTO_BOX / max(width, height)
        top = (pdf.h - height * scale) / 2
        pdf.image(io.BytesIO(picture), (pdf.w - width * scale) / 2, top, width * scale, height * scale)
    lines = pdf.multi_cell(0, 7.5, title, align="C", dry_run=True, output="LINES")
    pdf.set_xy(pdf.l_margin, max(pdf.t_margin, top - 10 - 7.5 * len(lines)))
    pdf.multi_cell(0, 7.5, title, align="C")


if __name__ == "__main__":
    command, site, *rest = sys.argv[1:]
    if command == "list":  # prints the ids for GitHub to hand out to separate machines, slowest first
        articles = _articles(_load(Path(site) / "data" / "articles.json"))
        print(json.dumps([a["id"] for a in sorted(articles, key=lambda a: a["kind"] != "paper")]))
    elif command == "write":
        from .models import write_up
        from .request import uses_new_model
        ours = uses_new_model(site)
        print(f"Papers are written up by {'our own model' if ours else 'the general paper model'}.", flush=True)
        write_up_article(site, fetch_from_web,
                         lambda kind, text, related: write_up(kind, text, related, summarizer=ours), *rest)
    elif command == "build":
        build_digest(site, rest[0], fetch_from_web, rest[1])
