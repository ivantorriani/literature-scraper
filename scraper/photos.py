"""Famous photographs from Wikimedia Commons, all 4:3 and in the public domain or CC0.

They are listed by file name in famous.txt, and used on the website and in the PDF."""
import io
import random
import sys
from pathlib import Path
from urllib.parse import quote

from PIL import Image

FILE = "https://commons.wikimedia.org/wiki/Special:FilePath/"
FAMOUS = Path(__file__).with_name("famous.txt")
SHAPE = 4 / 3
SLACK = 0.02  # scans are rarely exact to the pixel
WIDTH = 960  # one of the sizes Wikimedia keeps ready
LONGEST_SIDE = 800  # pixels, about 155 per inch in the PDF


def choose(fetch, count, used=()):
    """Up to `count` different photos as [(address, jpeg)]. Fewer, or none, if Commons is down.

    Those never shown come first, in no particular order, and then those shown longest ago. `used` is in the order shown."""
    addresses = [f"{FILE}{quote(name)}?width={WIDTH}" for name in names()]
    random.shuffle(addresses)
    shown = {address: place for place, address in enumerate(used)}
    chosen = []
    for address in sorted(addresses, key=lambda address: shown.get(address, -1)):
        if len(chosen) == count:
            break
        photo = load(fetch, address)
        if photo:
            chosen.append((address, photo))
    return chosen


def names():
    return [line for line in FAMOUS.read_text().splitlines() if line and not line.startswith("#")]


def load(fetch, address):
    """The photo as a small jpeg, or None if it can't be read or isn't 4:3."""
    try:
        image = Image.open(io.BytesIO(fetch(address)))
        if abs(image.width / image.height / SHAPE - 1) > SLACK:
            raise ValueError(f"{image.width} by {image.height} is not 4:3")
        image = image.convert("L" if image.mode == "L" else "RGB")
        image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
        file = io.BytesIO()
        image.save(file, "JPEG", quality=60, optimize=True)
        return file.getvalue()
    except Exception as error:
        print(f"Photos: skipped {address}: {type(error).__name__}: {error}", file=sys.stderr)


def size(photo):
    return Image.open(io.BytesIO(photo)).size
