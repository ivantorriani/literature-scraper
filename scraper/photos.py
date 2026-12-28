"""Photographs from the golden age of Hollywood, from Wikimedia Commons, all in the public domain or CC0.

They come from its collection of stills from American films, which includes studio portraits and pictures of film sets."""
import io
import json
import re
import sys
from urllib.parse import urlencode

from PIL import Image

API = "https://commons.wikimedia.org/w/api.php?"
SEARCH = ('deepcat:"Film stills of films of the United States" haslicense:unrestricted filemime:image/jpeg filew:>800 '
          "-trailer -screenshot -poster -documentary -convention -supporters -intro -lobby -Screenland -minstrel -blackface")
GOLDEN_AGE = range(1920, 1961)
WIDTH = 960  # one of the sizes Wikimedia keeps ready
LONGEST_SIDE = 800  # pixels, about 155 per inch in the PDF


def choose(fetch, count, used=()):
    """Up to `count` different photos as [(address, jpeg)], new ones first. Fewer, or none, if Commons is down."""
    found = {}
    for _ in range(3):  # each search returns 50 at random
        try:
            found.update(_search(fetch))
        except Exception as error:
            print(f"Photos: {type(error).__name__}: {error}", file=sys.stderr)
        if len(found.keys() - set(used)) >= count + 5:
            break
    chosen = []
    for address in sorted(found, key=lambda address: address in used):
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
