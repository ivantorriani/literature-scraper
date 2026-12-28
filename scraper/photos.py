"""Black and white photographs from Wikimedia Commons, all in the public domain or CC0.

The website's photo is from the golden age of Hollywood: Commons' collection of stills from American films, which includes
studio portraits and pictures of film sets. The photos in the PDF are famous ones, listed by file name in famous.txt."""
import io
import json
import random
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlencode

from PIL import Image

API = "https://commons.wikimedia.org/w/api.php?"
FILE = "https://commons.wikimedia.org/wiki/Special:FilePath/"
FAMOUS = Path(__file__).with_name("famous.txt")
SEARCH = ('deepcat:"Film stills of films of the United States" haslicense:unrestricted filemime:image/jpeg filew:>800 '
          "-trailer -screenshot -poster -documentary -convention -supporters -intro -lobby -Screenland -minstrel -blackface")
GOLDEN_AGE = range(1920, 1961)
WIDTH = 960  # one of the sizes Wikimedia keeps ready
LONGEST_SIDE = 800  # pixels, about 155 per inch in the PDF


def choose(fetch, count, used=()):
    """Up to `count` different Hollywood photos as [(address, jpeg)], new ones first. Fewer, or none, if Commons is down."""
    found = {}
    for _ in range(3):  # each search returns 50 at random
        try:
            found.update(_search(fetch))
        except Exception as error:
            print(f"Photos: {type(error).__name__}: {error}", file=sys.stderr)
        if len(found.keys() - set(used)) >= count + 5:
            break
    return _load_first(fetch, sorted(found, key=lambda address: address in used), count)


def famous(fetch, count, used=()):
    """Up to `count` famous photographs as [(address, jpeg)].

    Those never shown come first, in no particular order, and then those shown longest ago. `used` is in the order shown."""
    addresses = [f"{FILE}{quote(name)}?width={WIDTH}" for name in names()]
    random.shuffle(addresses)
    shown = {address: place for place, address in enumerate(used)}
    return _load_first(fetch, sorted(addresses, key=lambda address: shown.get(address, -1)), count)


def names():
    return [line for line in FAMOUS.read_text().splitlines() if line and not line.startswith("#")]


def _load_first(fetch, addresses, count):
    chosen = []
    for address in addresses:
        if len(chosen) == count:
            break
        photo = load(fetch, address)
        if photo:
            chosen.append((address, photo))
    return chosen


def load(fetch, address):
    """The photo as a small gray jpeg, or None if it can't be read."""
    try:
        image = Image.open(io.BytesIO(fetch(address))).convert("L")
        image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
        file = io.BytesIO()
        image.save(file, "JPEG", quality=60, optimize=True)
        return file.getvalue()
    except Exception as error:
        print(f"Photos: skipped {address}: {type(error).__name__}: {error}", file=sys.stderr)


def size(photo):
    return Image.open(io.BytesIO(photo)).size


def _search(fetch):
    answer = json.loads(fetch(API + urlencode({
        "action": "query", "format": "json", "formatversion": 2, "generator": "search", "gsrnamespace": 6,
        "gsrlimit": 50, "gsrsort": "random", "gsrsearch": SEARCH,
        "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiextmetadatafilter": "DateTimeOriginal", "iiurlwidth": WIDTH})))
    pages = [page for page in answer.get("query", {}).get("pages", []) if page.get("imageinfo") and _year(page) in GOLDEN_AGE]
    images = [page["imageinfo"][0] for page in pages]
    return {image["thumburl"]: None for image in images if 0.6 < image["width"] / image["height"] < 1.8}


def _year(page):
    """The earliest year in the photo's title or date, or None."""
    dated = (page["imageinfo"][0].get("extmetadata") or {}).get("DateTimeOriginal", {}).get("value", "")
    return min((int(year) for year in re.findall(r"(?<!\d)(?:18|19|20)\d\d(?!\d)", f"{page.get('title', '')} {re.sub('<[^>]+>', ' ', str(dated))}")), default=None)
