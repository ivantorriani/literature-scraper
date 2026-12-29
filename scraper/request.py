"""What the reader asked for on the website: what to read about, in their own words, which model drafts the write-ups,
and how many pages the PDF can have.

It is used every morning until the reader changes it."""
import json
import sys
from pathlib import Path

LONGEST = 1000  # characters. The same as in site/index.html
PAGES = ["5", "10", "15", "20", "25", "30", "35", "40", "45"]  # the most pages the PDF can have. The same as in site/app.js


def save(root, text, new_model="yes", pages=PAGES[-1]):
    """`text` is what the reader typed. Nothing typed means the usual topics. `new_model` is "yes" or "no".

    `pages` is one of PAGES. Anything else means the most, which has room for all the day's articles."""
    saved = {"text": " ".join(text.split())[:LONGEST].strip(), "new_model": new_model == "yes",
             "pages": pages if pages in PAGES else PAGES[-1]}
    _file(root).write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")


def read(root):
    """What the reader typed, or nothing."""
    return _saved(root).get("text", "")


def uses_new_model(root):
    """Whether our own model drafts the write-ups. On unless it was turned off."""
    return bool(_saved(root).get("new_model", True))


def pages(root):
    """The most pages the PDF can have, photo pages included."""
    saved = _saved(root).get("pages")
    return int(saved if saved in PAGES else PAGES[-1])


def _saved(root):
    return json.loads(_file(root).read_text()) if _file(root).exists() else {}


def _file(root):
    return Path(root) / "data" / "request.json"


if __name__ == "__main__":
    save(*sys.argv[1:5])
