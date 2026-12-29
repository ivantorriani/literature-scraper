"""Turns what the reader typed into subjects to gather, and finds sources for the ones the scraper doesn't know yet.

A subject typed as the title of a topic in sources.py uses that topic's sources. For any other:
1. A small model on this machine splits the text into subjects, with a few searches and words for each.
2. Free public directories (Feedly, Google News and Substack) suggest sites, besides the ones already known.
3. Each site is read, and the model says which of its newest headlines are about the subject. A site is kept if some
   are and its articles can be read.
What was found is saved in data/found.json. It is used again until the text changes, and looked for again every week.

Words only gather headlines that could be about a subject. The model decides, because many words have other meanings:
in December, most news with "Rome" in it is about the Pope.
"""
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import feedparser
import lxml.html
import trafilatura

from . import request
from .scrape import _about, _plain, _read
from .sources import ALWAYS, TOPICS, USUAL, arxiv, feed

AGAIN = 7  # days until sources are looked for again
LONGEST = 45 * 60  # seconds a night. A new subject takes about 10 minutes on GitHub's computers
RECENT = 30  # days. A source with nothing about the subject in this time is not kept
OWN, GENERAL = 15, 20  # sources kept for a subject: those mostly about it, and those that sometimes are
MOST = 6  # subjects
LIST_ITEM = 5  # words. Commas between longer pieces belong to a sentence
EMPTY = r"\b(news|blogs?|magazines?|articles?|tips|guides?|latest|best|updates?|today)\b"  # says nothing about the subject
ENGLISH = {"the", "and", "of", "to", "is", "for", "with", "on"}
SITES = 90  # sites whose headlines the model reads
PUBLISHERS = 40  # sites in the news to look for a feed on
NOT_SITES = r"(^|\.)(google|youtube|reddit|facebook|twitter|x|instagram|tiktok|msn|yahoo|prnewswire|businesswire|globenewswire)\.\w+$"

PROMPT = """A reader typed what they want to read about. Turn it into the subjects to look for.

Rules:
- Make one subject for each separate thing they asked for. Usually that is one, or one for each item in a list. Never add a subject they did not ask for, and never split one subject into its parts.
- The text can be a whole paragraph. Its questions, examples and details explain the subject: use them to choose the searches and words, and do not make them subjects.
- title: the subject in 1 to 6 words, using the reader's own words where possible.
- searches: 3 searches of 1 to 3 words each. First the subject's most common name, then a clearly different name that writers use for it, then the slightly broader field that magazines and blogs about it would name. Leave out words such as news, blog, magazine, tips, guide, latest or best.
- words: 12 lowercase words or phrases of 1 or 2 words often seen in headlines about this subject, such as the names of its people, products, places, tools and events.

The reader typed: """
ANSWER = {"type": "object", "required": ["subjects"], "properties": {"subjects": {"type": "array", "items": {
    "type": "object", "required": ["title", "searches", "words"], "properties": {
        "title": {"type": "string"}, "searches": {"type": "array", "items": {"type": "string"}},
        "words": {"type": "array", "items": {"type": "string"}}}}}}}
LIST = """A reader wants to read about: {asked}

Below are numbered headlines from many sites. List the numbers of the ones that are about that subject itself. Leave out a headline that only shares a word or a place with it, that is about another subject, or that is an advert, a list of links or a notice. If you are not sure, leave it out.

{headlines}
"""
NUMBERS = {"type": "object", "required": ["about"], "properties": {"about": {"type": "array", "items": {"type": "integer"}}}}
SCORE = """A reader wants to read about: {asked}

Below are numbered headlines from many sites. For each one, in order, give a score from 0 to 3 for how well it fits what the reader asked for:
3 = it is about exactly this subject
2 = it is about a part of this subject, or a person, place or event that belongs to it
1 = it is about a neighbouring subject, or only shares a word or a place with it
0 = it has nothing to do with it, or the headline does not say what it is about

{headlines}
"""
SCORES = {"type": "object", "required": ["scores"], "properties": {"scores": {"type": "array", "items": {
    "type": "object", "required": ["number", "score"],
    "properties": {"number": {"type": "integer"}, "score": {"type": "integer", "enum": [0, 1, 2, 3]}}}}}}
AT_ONCE = 25  # headlines the model reads at a time
SAMPLE = 4  # headlines read from each site


def topics(root, fetch, ask, now, known=TOPICS):
    """What to gather, as {id: topic} like TOPICS, and always the companies' research.

    ask(prompt, form) returns the model's answer as JSON text in that form.
    """
    text = request.read(root)
    picked, rest = _known(text, known)
    if not text:
        picked = USUAL
    chosen = {name: known[name] for name in picked}
    for subject in _found(root, rest, fetch, ask, now, known) if rest else []:
        chosen.setdefault(re.sub(r"\W+", "-", subject["title"].lower()).strip("-"), {
            **subject, "words": pattern(subject["words"]), "judge": lambda articles, subject=subject: judge(subject, articles, ask)})
    return {**chosen, ALWAYS: known[ALWAYS]}


def _known(text, known):
    """(the topics whose whole title was typed, the rest of the text)"""
    picked = []
    for name in sorted(known, key=lambda name: -len(known[name]["title"])):
        title = rf"(^|[,;]|\band\b)\s*{re.escape(known[name]['title'])}\s*(?=$|[,;.]|\band\b)"
        text, times = re.subn(title, r"\1", text, flags=re.I)
        if times:
            picked.append(name)
    rest = re.sub(r"^(\W|\band\b)+|(\W|\band\b)+$", "", text, flags=re.I)
    return [name for name in known if name in picked], rest


def _found(root, text, fetch, ask, now, known):
    file, today = Path(root) / "data" / "found.json", now.date()
    saved = json.loads(file.read_text()) if file.exists() else {}
    same = saved.get("text") == text
    recent = same and date.fromisoformat(saved["date"]) > today - timedelta(days=AGAIN)
    wanted = saved["subjects"] if same else _split(text, ask)
    if all(recent and _has_sources(subject) for subject in wanted):
        return wanted

    everyday = _feeds(fetch, known)
    subjects = []
    began = time.time()
    for subject in wanted:
        if recent and _has_sources(subject):  # one without any is tried again every night
            subjects.append(subject)
            continue
        try:
            if time.time() - began > LONGEST:
                raise TimeoutError("no time left tonight, so it is looked for tomorrow")
            found = find(subject, fetch, ask, today, everyday)
        except Exception as error:
            print(f"{subject['title']}: {type(error).__name__}: {error}", file=sys.stderr)
            found = {"own": [], "general": []}
        if _has_sources(found) or "own" not in subject:  # otherwise keep last week's
            subject = {**subject, **found}
        subjects.append(subject)
    understood = not any(subject.get("guessed") for subject in subjects)
    file.write_text(json.dumps({"text": text if understood else None, "date": saved["date"] if recent else today.isoformat(),
                                "subjects": subjects}, indent=1, ensure_ascii=False) + "\n")
    return subjects


def _has_sources(subject):
    return bool(subject.get("own") or subject.get("general"))


def _split(text, ask):
    """The subjects in the text, each with searches. Commas separate the items of a list. The model reads sentences whole."""
    parts = [part for part in (re.sub(r"^\W*(and|also)\b|[\s.]+$", "", part.strip(), flags=re.I).strip()
                               for part in re.split(r"[,;\n]", text)) if part]
    if any(len(part.split()) > LIST_ITEM for part in parts):
        parts = [text]
    return [subject for part in parts[:MOST] for subject in _read_part(part, ask)][:MOST]


def _read_part(text, ask):
    """The subjects in a part of the text. Without the model, it is one subject."""
    try:
        subjects = json.loads(ask(PROMPT + json.dumps(text, ensure_ascii=False), ANSWER))["subjects"]
        subjects = [{"title": _plain(s["title"]), "asked": text, "searches": list(dict.fromkeys(search for search in (
            _plain(re.sub(EMPTY, "", search.lower())) for search in s["searches"]) if search))[:3],
            "words": [word for word in (_plain(word).lower() for word in s["words"]) if len(word) > 1][:20]} for s in subjects]
        subjects = [s for s in subjects if s["title"] and s["searches"]]
        if len(subjects) == 1 and len(text.split()) <= 4:  # short enough to be the name itself
            subjects[0]["title"] = text
        if subjects:
            for subject in subjects if len(subjects) > 1 else []:
                subject["asked"] = subject["title"]
            for subject in subjects:
                if len(subject["title"].split()) <= 4:  # short enough to search for as it is
                    subject["searches"] = list(dict.fromkeys([subject["title"].lower(), *subject["searches"]]))[:3]
                subject["words"] = list(dict.fromkeys([*subject["searches"], *subject["words"]]))
            return subjects
    except Exception as error:
        print(f"The model could not read the text: {type(error).__name__}: {error}", file=sys.stderr)
    return [{"title": text[:60], "asked": text, "searches": [text.lower()], "words": [text.lower()], "guessed": True}]


def pattern(words):
    return "|".join(re.escape(word) for word in words)


def judge(subject, articles, ask):
    """The articles that fit the subject, going by their titles and first words. The model gives each one a score."""
    return _read_headlines(SCORE, SCORES, subject, articles, ask,
                           lambda answer: {s["number"] for s in answer["scores"] if s["score"] >= 2})


def _quick_judge(subject, articles, ask):
    """The same, quicker and less strict. Good enough to tell which sites write about the subject."""
    return _read_headlines(LIST, NUMBERS, subject, articles, ask, lambda answer: set(answer["about"]))


def _read_headlines(prompt, form, subject, articles, ask, kept):
    found, failed = [], None
    batches = [articles[start:start + AT_ONCE] for start in range(0, len(articles), AT_ONCE)]
    for some in batches:
        lines = [f"{n}. {a['title'][:140]}" + (f" ({a['text'][:90]})" if a["text"] else "") for n, a in enumerate(some, 1)]
        try:
            numbers = kept(json.loads(ask(prompt.format(asked=subject["asked"], headlines="\n".join(lines)), form)))
        except (ValueError, KeyError) as error:  # one unusable answer only loses its own headlines
            failed = error
            print(f"{subject['title']}: unusable answer: {error}", file=sys.stderr)
            continue
        found.append([a for n, a in enumerate(some, 1) if n in numbers])
    if failed and not found:
        raise failed
    return [a for some in found for a in some]


# --- Finding sources ---

def find(subject, fetch, ask, today, everyday):
    """Tested sources for the subject, as {"own": mostly about it, "general": sometimes about it}.

    `everyday` is [(source, its articles)] for the feeds that are already known.
    """
    began = time.time()
    with ThreadPoolExecutor(6) as pool:
        news = [site for sites in pool.map(lambda search: _news(search, fetch), subject["searches"]) for site in sites]
        listed = [s for sources in pool.map(lambda search: _feedly(search, fetch) + _substack(search, fetch),
                                            subject["searches"]) for s in sources]
    named = {_same(s["url"]) for s in listed}  # their own name matches the subject
    publishers = [site for site, _ in Counter(news).most_common(PUBLISHERS)]
    with ThreadPoolExecutor(24) as pool:
        listed += [s for s in pool.map(lambda site: _feed_of(site, fetch), publishers) if s]
        listed.append(arxiv(" OR ".join(f'abs:"{search}"' for search in subject["searches"])))
        candidates = list({_same(s["url"]): s for s in reversed(listed)}.values())
        read = [*zip(candidates, pool.map(lambda source: _read(source, fetch, quiet=True), candidates)), *everyday]
        samples = [s for s in (_sample(source, articles or [], subject, named, today) for source, articles in read) if s]
        samples = list({_site(s["source"]): s for s in sorted(samples, key=lambda s: s["promise"])}.values())
        samples = sorted(samples, key=lambda s: -s["promise"])[:SITES]
        about = {a["id"] for a in _quick_judge(subject, [a for s in samples for a in s["articles"]], ask)}
        for sample in samples:
            sample["about"] = [a for a in sample["articles"] if a["id"] in about]
        good = [s for s in samples if s["about"]]
        good = [s for s, works in zip(good, pool.map(lambda s: _readable(s["about"][0], fetch), good)) if works]
    good.sort(key=lambda s: -len(s["about"]) / len(s["articles"]) - s["source"]["trust"])
    own = [s["source"] for s in good if s["newest"] and len(s["about"]) >= len(s["articles"]) / 2][:OWN]
    general = [s["source"] for s in good if s["source"] not in own][:GENERAL]
    print(f"{subject['title']}: {len(own)} sources about it and {len(general)} that sometimes are, from {len(read)} read "
          f"and {len(samples)} judged in {time.time() - began:.0f} seconds", file=sys.stderr)
    return {"own": own, "general": general}


def _sample(source, articles, subject, named, today):
    """A few of the source's articles for the model to judge, or None if it has nothing that could be about the subject.

    They are its newest ones if it seems to be mostly about the subject, and otherwise the ones with the subject's words.
    """
    recent = sorted((a for a in articles if today - timedelta(days=RECENT) <= date.fromisoformat(a["date"]) <= today),
                    key=lambda a: a["date"], reverse=True)
    if not recent or not _english(recent):
        return None
    words = pattern(subject["words"])
    matching = sorted((a for a in recent if _about(a, words)), key=lambda a: -_about(a, words))
    newest = _same(source["url"]) in named or len(matching) >= len(recent) / 2
    chosen = (recent if newest else matching)[:SAMPLE]
    if chosen:
        return {"source": source, "articles": chosen, "newest": newest,
                "promise": 3 * newest + min(3, _about(matching[0], words) if matching else 0) + source["trust"]}


def _english(articles):
    words = [word for a in articles for word in f"{a['title']} {a['text']}".lower().split()]
    return sum(word in ENGLISH for word in words) >= 0.04 * len(words)


def _readable(article, fetch):
    """Whether the article's words can be read, as the write-up will need."""
    if article["kind"] == "paper":
        return True
    try:
        text = trafilatura.extract(fetch(article["link"]).decode("utf-8", "replace"), include_comments=False)
        return len((text or "").split()) >= 150
    except Exception:
        return False


def _feeds(fetch, known):
    """The known sources that are feeds, with their articles."""
    feeds = {s["url"]: s for topic in known.values() for s in topic["own"] + topic["general"] if s["type"] == "feed"}
    with ThreadPoolExecutor(24) as pool:
        return [(s, a) for s, a in zip(feeds.values(), pool.map(lambda s: _read(s, fetch, quiet=True), feeds.values())) if a]


# --- Directories of sites. If one is down, the others are used. ---

def _asks(directory):
    def ask(search, fetch):
        try:
            return directory(search, fetch)
        except Exception as error:
            print(f"{directory.__name__.strip('_')}: {type(error).__name__}: {error}", file=sys.stderr)
            return []
    return ask


@_asks
def _news(search, fetch):
    """The sites with headlines about it this month."""
    address = f"https://news.google.com/rss/search?q={quote(f'"{search}"')}+when:{RECENT}d&hl=en-US&gl=US&ceid=US:en"
    entries = feedparser.parse(fetch(address)).entries
    return [e.source["href"] for e in entries if e.get("source", {}).get("href")]


@_asks
def _feedly(search, fetch):
    found = json.loads(fetch(f"https://cloud.feedly.com/v3/search/feeds?query={quote(search)}&count=30&locale=en"))["results"]
    # The more people follow a site there, the more it is trusted.
    return [feed(_plain(f["title"])[:60], f["feedId"][5:], 0.8 if f.get("subscribers", 0) >= 5000 else 0.6 if f.get("subscribers", 0) >= 200 else 0.4)
            for f in found if f.get("title") and f.get("language", "en") == "en" and _allowed(f["feedId"][5:])]


@_asks
def _substack(search, fetch):
    found = json.loads(fetch(f"https://substack.com/api/v1/publication/search?query={quote(search)}&page=0&limit=15"))
    return [feed(_plain(p["name"])[:60], f"https://{p['subdomain']}.substack.com/feed", 0.4)
            for p in found.get("results") or found.get("publications") or [] if re.fullmatch(r"[\w-]+", p["subdomain"])]


def _feed_of(site, fetch):
    """The feed a site names on its front page, or None."""
    try:
        if not _allowed(site):
            return None
        page = lxml.html.fromstring(fetch(site, patient=False))
        links = page.xpath("//link[@rel='alternate' and (contains(@type, 'rss') or contains(@type, 'atom'))]/@href")
        links = [link for link in links if "comment" not in link]
        name = page.xpath("string(//meta[@property='og:site_name']/@content)") or urlsplit(site).netloc.removeprefix("www.")
        address = urljoin(site, links[0])
        return feed(_plain(name)[:60], address, 0.5) if _allowed(address) else None
    except Exception:
        return None


def _allowed(address):
    """Ordinary websites only: these addresses come from directories anyone can add to."""
    parts = urlsplit(address)
    host = parts.hostname or ""
    return (parts.scheme in ("http", "https") and parts.port in (None, 80, 443) and not parts.username
            and bool(re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", host)) and not host.endswith((".local", ".internal"))
            and not re.search(NOT_SITES, host))


def _same(address):
    return re.sub(r"^https?://(www\.)?|/+$", "", address)


def _site(source):
    """One site can offer the same articles in several feeds. arXiv and shared hosts are told apart by their address."""
    host = (urlsplit(source["url"]).hostname or "").removeprefix("www.")
    return source["url"] if re.search(r"arxiv|feedburner|medium\.com|rss\.app", host) else host
