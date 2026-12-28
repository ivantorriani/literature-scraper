"""What the reader asked for on the website: what to read about, in their own words, and which model writes up the papers.

It is used every morning until the reader changes it."""
import json
import sys
from pathlib import Path

LONGEST = 300  # characters


def save(root, text, new_model="no"):
    """`text` is what the reader typed. Nothing typed means the usual topics. `new_model` is "yes" or "no"."""
    saved = {"text": " ".join(text.split())[:LONGEST].strip(), "new_model": new_model == "yes"}
    _file(root).write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")


def read(root):
    """What the reader typed, or nothing."""
    return _saved(root).get("text", "")


def uses_new_model(root):
    """Whether the reader asked for our own model to write up the papers. Off unless they turned it on."""
    return bool(_saved(root).get("new_model"))


def _saved(root):
    return json.loads(_file(root).read_text()) if _file(root).exists() else {}


def _file(root):
    return Path(root) / "data" / "request.json"


if __name__ == "__main__":
    save(*sys.argv[1:4])
