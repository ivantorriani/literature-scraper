"""The digest job: summarize the chosen articles and add one PDF to the Archive."""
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
PAGE = (450, 750)  # fewest and most words in a summary, which come to 1 to 2 printed pages
PART_WORDS = {"paper": 2800, "blog": 700}  # how much each model can read at once
MOST_PARTS = 8


def make_digest(root, fetch, model, ids, today):
    """Save archive/<today>.pdf under root and add it to archive/index.json.

    model(kind, text, low, high) returns a summary of `text` between `low` and `high` words long.
    """
    root = Path(root)
    saved = json.loads((root / "data" / "articles.json").read_text())
    known = {a["id"]: a for topic in saved["topics"] for a in topic["articles"]}
    if not ids or any(i not in known for i in ids):
        raise ValueError("Those articles are not in the latest scrape. Run it again and choose from the new list.")
    chosen = [a for i, a in known.items() if i in ids]

    entries = []
    for article in chosen:
        print(f"Summarizing: {article['title']}", flush=True)
        try:
            summary = _summarize(_full_text(article, fetch), article["kind"], model)
        except Exception as error:
            print(f"  could not read it: {type(error).__name__}: {error}", file=sys.stderr)
            summary = ["This article could not be read automatically. Use the link above to open it."]
        entries.append((article, summary))

    archive = root / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    _write_pdf(archive / f"{today}.pdf", entries, today)
    index_file = archive / "index.json"
    index = json.loads(index_file.read_text()) if index_file.exists() else []
    index = [entry for entry in index if entry["date"] != today]
    index.append({"date": today, "file": f"{today}.pdf", "titles": [a["title"] for a in chosen]})
    index.sort(key=lambda entry: entry["date"], reverse=True)
    index_file.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n")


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


def _summarize(text, kind, model):
    """Summarize part by part, so the result is long enough to be worth reading."""
    words = text.split()
    # A short post cannot fill a page without repeating itself, so aim for a third of its length at most.
    low, high = (min(limit, len(words) // 3) for limit in PAGE)
    count = min(MOST_PARTS, -(-len(words) // PART_WORDS[kind]))
    size = -(-len(words) // count)
    parts = [" ".join(words[i:i + size]) for i in range(0, len(words), size)]
    return [model(kind, part, low // count, high // count) for part in parts]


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
        for paragraph in summary:
            write(paragraph, 10, 5.4, gap=2.5)
    pdf.output(path)


if __name__ == "__main__":
    from .models import summarize
    site, chosen_ids, reader_date = sys.argv[1:4]
    date.fromisoformat(reader_date)
    make_digest(site, fetch_from_web, summarize, chosen_ids.split(","), reader_date)
