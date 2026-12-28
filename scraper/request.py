"""What the reader asked for on the website: what to read about, in their own words, which model writes up the papers,
and how long each write-up should be.

It is used every morning until the reader changes it."""
import json
import sys
from pathlib import Path

LONGEST = 300  # characters
PAGES = ["0.5", "1", "1.5", "2", "2.5", "3"]  # how long each write-up can be. The same as in site/app.js


def save(root, text, new_model="no", pages="1"):
    """`text` is what the reader typed. Nothing typed means the usual topics. `new_model` is "yes" or "no".

    `pages` is one of PAGES. Anything else means the usual 1 page."""
    saved = {"text": " ".join(text.split())[:LONGEST].strip(), "new_model": new_model == "yes",
             "pages": pages if pages in PAGES else "1"}
    _file(root).write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")


def read(root):
    """What the reader typed, or nothing."""
    return _saved(root).get("text", "")


def uses_new_model(root):
    """Whether the reader asked for our own model to write up the papers. Off unless they turned it on."""
    return bool(_saved(root).get("new_model"))


def pages(root):
    """How long each write-up should be, in pages. 1 unless the reader changed it."""
    return float(_saved(root).get("pages", "1"))


def _saved(root):
    return json.loads(_file(root).read_text()) if _file(root).exists() else {}


def _file(root):
    return Path(root) / "data" / "request.json"


if __name__ == "__main__":
    save(*sys.argv[1:5])
