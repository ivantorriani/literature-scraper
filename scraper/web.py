"""Fetches pages from the internet."""
import gzip
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from urllib.parse import urlsplit

# Seconds to leave between two requests to the same site. arXiv asks for 3, and Phys.org refuses faster readers.
PAUSE = {"export.arxiv.org": 3, "phys.org": 1, "techxplore.com": 1,
         "commons.wikimedia.org": 1}
_turns = defaultdict(lambda: threading.Semaphore(3))
for _site in PAUSE:
    _turns[_site] = threading.Semaphore(1)


def fetch(url, patient=True):
    """Try twice, because arXiv in particular is sometimes slow to answer. If not `patient`, once and for less long."""
    if not patient:
        return _get(url, 10)
    try:
        return _get(url)
    except urllib.error.HTTPError as error:
        if error.code not in (429, 500, 502, 503, 504):
            raise
    except OSError:
        pass
    time.sleep(5)
    return _get(url)


def _get(url, timeout=30):
    site = urlsplit(url).netloc
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (literature-scraper)"})
    with _turns[site]:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
                # Google DeepMind compresses its feed without being asked to.
                return gzip.decompress(body) if response.headers.get("Content-Encoding") == "gzip" else body
        finally:
            time.sleep(PAUSE.get(site, 0))
