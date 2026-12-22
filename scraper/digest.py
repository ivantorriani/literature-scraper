"""The digest job: summarize each chosen article, then put them in one PDF in the Archive."""
import io
import json
import re
import sys
from datetime import date
from pathlib import Path

import trafilatura
from fpdf import FPDF
from pypdf import PdfReader

from .web import fetch as fetch_from_web

FONTS = Path(__file__).parent / "fonts"
UNREADABLE = "This article could not be read automatically. Use the link above to open it."
MOST_WORDS = 750  # in one summary, which comes to 2 printed pages at most


def summarize_article(root, fetch, model, article_id, folder):
    """Summarize one article and save the result, or the fact that it couldn't be read, in `folder`.

    model(kind, text) returns a summary of `text` as a list of paragraphs. kind is "paper" or "blog".
    If the model itself fails, this raises, so the job can be tried again.
    """
    [article] = _chosen(root, [article_id])
    print(f"Summarizing: {article['title']}", flush=True)
    try:
        text = _full_text(article, fetch)
    except Exception as error:
        print(f"  could not read it: {type(error).__name__}: {error}", file=sys.stderr)
        summary = None
    else:
        summary = _limit(model(article["kind"], text))
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{article_id}.json").write_text(json.dumps(summary, ensure_ascii=False))


def build_digest(root, ids, folder, today, articles=None):
    """Save archive/<today>.pdf under root from the summaries in `folder`, and add it to archive/index.json.

    `articles` is the articles file the ids were chosen from, in case a newer scrape has replaced it since.
    """
    chosen = _chosen(root, ids, articles)
    entries = []
    for article in chosen:
        file = Path(folder) / f"{article['id']}.json"
        entries.append((article, json.loads(file.read_text()) if file.exists() else None))
    if not any(summary for _, summary in entries):
        raise RuntimeError("None of the articles could be summarized.")

    archive = Path(root) / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    _write_pdf(archive / f"{today}.pdf", entries, today)
    index_file = archive / "index.json"
    index = json.loads(index_file.read_text()) if index_file.exists() else []
    index = [entry for entry in index if entry["date"] != today]
    index.append({"date": today, "file": f"{today}.pdf", "titles": [a["title"] for a in chosen]})
    index.sort(key=lambda entry: entry["date"], reverse=True)
    index_file.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n")


def _chosen(root, ids, articles=None):
    saved = json.loads(Path(articles or Path(root) / "data" / "articles.json").read_text())
    known = {a["id"]: a for topic in saved["topics"] for a in topic["articles"]}
    if not ids or any(i not in known for i in ids):
        raise ValueError("Those articles are not in the latest scrape. Run it again and choose from the new list.")
    return [a for i, a in known.items() if i in ids]


def _full_text(article, fetch):
    """The article's words. Used to write the summary, never saved."""
    if article["kind"] == "paper":
        number = article["link"].rsplit("/", 1)[1]
        try:
            text = _from_page(fetch(f"https://arxiv.org/html/{number}"))
        except Exception:  # not every paper has a web version
            pdf = PdfReader(io.BytesIO(fetch(f"https://arxiv.org/pdf/{number}")))
            text = "\n".join(page.extract_text() for page in pdf.pages)
        text = re.split(r"\n\W*(?:\d+\.?\s*)?(?:References|Bibliography|Acknowledge?ments?)\W*\n", text, flags=re.I)[0]
    else:
        text = _from_page(fetch(article["link"]))
    if len(text.split()) < 80:
        raise ValueError("too little text on the page")
    return text


def _from_page(html):
    text = trafilatura.extract(html.decode("utf-8", "replace"), include_tables=False, include_comments=False)
    if not text or len(text.split()) < 80:
        raise ValueError("no article text on the page")
    return text


def _limit(paragraphs):
    """Drop whole sentences from the end until the summary fits on two pages."""
    kept, room = [], MOST_WORDS
    for paragraph in paragraphs:
        sentences = []
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            room -= len(sentence.split())
            if room < 0:
                break
            sentences.append(sentence)
        if sentences:
            kept.append(" ".join(sentences))
        if room < 0:
            break
    if not kept:
        raise ValueError("the summary was empty")
    return kept


def _write_pdf(path, entries, today):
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

    for article, summary in entries:
        pdf.add_page()
        write(article["title"], 15, 7, "B", 2)
        write(f"{article['source']}  ·  {article['date']}", 9, 5)
        write(article["link"], 9, 5, gap=5, link=article["link"])
        for paragraph in summary or [UNREADABLE]:
            write(paragraph, 10, 5.4, gap=2.5)
    pdf.output(path)


if __name__ == "__main__":
    command, site, *rest = sys.argv[1:]
    if command == "check":  # prints the chosen ids as a list GitHub can hand out to separate machines
        print(json.dumps([a["id"] for a in _chosen(site, rest[0].split(","))]))
    elif command == "summarize":
        from .models import summarize
        summarize_article(site, fetch_from_web, summarize, *rest)
    elif command == "build":
        chosen_ids, summaries, reader_date, articles_file = rest
        date.fromisoformat(reader_date)
        build_digest(site, chosen_ids.split(","), summaries, reader_date, articles_file)
