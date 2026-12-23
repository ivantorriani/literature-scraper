"""Finds a small picture from an article itself, to show next to its title in the Archive."""
import io
import re
import sys
from urllib.parse import urljoin

import lxml.html
from PIL import Image

SMALLEST = 300  # px on the longest side. Portraits of authors and icons are smaller.
LONGEST_SIDE = 320
TRIES = 5
NOT_PICTURES = r"logo|banner|avatar"


def from_article(address, page, fetch):
    """The first real picture in the article as a small jpeg, or None if it has none."""
    try:
        addresses = _in_text(address, page)
    except Exception as error:
        print(f"  could not look for a picture: {type(error).__name__}: {error}", file=sys.stderr)
        return None
    for picture in addresses[:TRIES]:
        try:
            small = _small(fetch(picture))
        except Exception:  # a drawing that isn't a photo file, or one that can't be reached
            continue
        if small:
            return small
    return None


def _in_text(address, page):
    """Addresses of the pictures inside the article's text, not those of menus or other articles below it."""
    tree = lxml.html.fromstring(page)
    images = tree.xpath("//figure//img") if "arxiv.org" in address else _body(tree).iter("img")
    found = []
    for image in images:
        # Some pages hold a blank placeholder in src until the reader scrolls down.
        sources = [image.get(name) for name in ("data-src", "data-lazy-src", "src")]
        source = next((s for s in sources if s and not s.startswith("data:")), None)
        if source and not re.search(NOT_PICTURES, f"{source} {image.get('alt')}", re.I):
            found.append(urljoin(address, source))
    return list(dict.fromkeys(found))


def _body(tree):
    """The smallest part of the page that holds most of its words."""
    words = {p: len(p.text_content().split()) for p in tree.iter("p")}
    part, most = tree, sum(words.values()) * 0.7
    while most:
        inside = {child: sum(words[p] for p in child.iter("p")) for child in part if isinstance(child.tag, str)}
        largest = max(inside, key=inside.get, default=None)
        if largest is None or largest.tag == "p" or inside[largest] < most:
            break
        part = largest
    return part


def _small(file):
    image = Image.open(io.BytesIO(file))
    image.seek(getattr(image, "n_frames", 1) // 2)  # animations often start on an empty picture
    if max(image.size) < SMALLEST or max(image.size) > 6 * min(image.size):
        return None
    image = image.convert("RGBA")
    image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    paper = Image.new("RGB", image.size, "white")
    paper.paste(image, mask=image.getchannel("A"))
    small = io.BytesIO()
    paper.save(small, "JPEG", quality=75, optimize=True)
    return small.getvalue()
