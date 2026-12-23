"""The topics the reader picked on the website. They are used every morning until the reader changes them."""
import json
import sys
from pathlib import Path

from .sources import TOPICS, USUAL

MOST = 20  # one article each


def save(root, picked):
    """`picked` is the ids of the topics, separated by commas."""
    ids = [name for name in dict.fromkeys(picked.split(",")) if name in TOPICS][:MOST]
    if not ids:
        raise ValueError("None of those topics exist. Reload the page and pick again.")
    _file(root).write_text(json.dumps({"topics": ids}, indent=1) + "\n")


def read(root, topics=TOPICS):
    """The ids of the picked topics, or the usual ones if there are none."""
    saved = json.loads(_file(root).read_text()).get("topics", []) if _file(root).exists() else []
    return [name for name in saved if name in topics] or USUAL


def _file(root):
    return Path(root) / "data" / "request.json"


if __name__ == "__main__":
    save(*sys.argv[1:3])
