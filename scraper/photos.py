"""Black and white city photographs from Wikimedia Commons, all in the public domain or CC0."""
import io
import json
import sys
from urllib.parse import urlencode

from PIL import Image

API = "https://commons.wikimedia.org/w/api.php?"
PLACES = ("street scene|skyline|skyscraper|city at night|broadway|times square|brooklyn bridge|manhattan|rooftops|"
          "street in|streets of|at night|avenue|boulevard|rue d|downtown|straatbeeld|verkeer op|state street|"
          "piccadilly|platz|flatiron|street corner|wall street|bowery|harlem|sidewalk|traffic|tram |streetcar|"
          "place de|quai |gran via|strasse|straße|cityscape|city view|night view|market street|main street")
SEARCH = ('deepcat:"Black and white photographs of cities" haslicense:unrestricted filemime:image/jpeg filew:>1200 '
          "-HABS -HAER -HALS -war -raid -ceremonies -committee -parade -portrait -panoramic -funeral -church -LCCN -map -drawing -soldiers -riot "
          f"intitle:/({PLACES})/i")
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
        "prop": "imageinfo", "iiprop": "url|size", "iiurlwidth": WIDTH})))
    images = [page["imageinfo"][0] for page in answer.get("query", {}).get("pages", []) if page.get("imageinfo")]
    return {image["thumburl"]: None for image in images if 0.6 < image["width"] / image["height"] < 1.8}
