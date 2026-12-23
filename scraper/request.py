"""What the reader asked for: saved from the website's text box and used every morning until it changes."""
import json
import re
import sys
from pathlib import Path

LONGEST = 1000  # characters
FILLER = set("""a about also am an and any anything are article articles as at be been but by can do does for from
get give has have how i i'd i'm im in interested into is it its just know latest learn like look looking lot me more
my new news of on or paper papers please read recent really related research show some something stuff that the
their them then there these they thing things this to today tomorrow topic topics want was we what when where which
who will with work would you your""".split())


def save(root, text):
    text = " ".join(text.split())[:LONGEST]
    _file(root).write_text(json.dumps({"text": text}, indent=1, ensure_ascii=False) + "\n")


def read(root):
    return json.loads(_file(root).read_text())["text"] if _file(root).exists() else ""


def terms(text, ask):
    """(wanted, unwanted) search terms. ask(text) returns the model's lines; "NOT " marks an unwanted one."""
    try:
        lines = ask(text)
    except Exception as error:
        print(f"The model could not read the request: {type(error).__name__}: {error}", file=sys.stderr)
        lines = []
    wanted, unwanted = [], []
    for line in lines:
        words = re.sub(r"^[\s\-*•\d.)]+", "", line)
        no = re.match(r"not\b[:\s]*", words, re.I)
        term = " ".join(re.sub(r"[^\w\s+#.-]", " ", words[no.end():] if no else words).lower().split()).strip(".- ")
        group = unwanted if no else wanted
        if term and len(term.split()) <= 5 and term not in group:
            group.append(term)
    if not wanted and not unwanted:  # no help from the model, so search for the reader's own words
        words = re.findall(r"[\w+#-]{2,}", text.lower())
        wanted = list(dict.fromkeys(word for word in words if word not in FILLER))
    return wanted[:15], unwanted[:15]


def _file(root):
    return Path(root) / "data" / "request.json"


if __name__ == "__main__":
    save(*sys.argv[1:3])
