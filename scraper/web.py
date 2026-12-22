"""Fetches pages from the internet."""
import time
import urllib.error
import urllib.request


def fetch(url):
    """Try twice, because arXiv in particular is sometimes slow to answer."""
    try:
        return _get(url)
    except urllib.error.HTTPError as error:
        if error.code not in (429, 500, 502, 503, 504):
            raise
    except OSError:
        pass
    time.sleep(5)
    return _get(url)


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (literature-scraper)"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()
