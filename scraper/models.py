"""Runs the models through Ollama, on this machine: nothing is sent to an AI service.

A specialist model drafts an accurate summary, one for papers and one for blog posts. Then a general model
rewrites the draft for someone who is new to the subject.
Ollama must be installed. Most models are 7 to 9 GB, and each is downloaded the first time it is used.
"""
import hashlib
import json
import re
import subprocess
import tempfile
import time
import urllib.request
from functools import lru_cache
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434/api"
MODELS = {
    # Trained by Inference.net and LAION on 110,000 research papers (Apache 2.0).
    "paper": "hf.co/mradermacher/Paper-Summarizer-Qwen3-14B-GGUF:Q4_K_M",
    # Google's Gemma 4 12B, tuned by Abacus.AI to use only what the article says (Apache 2.0).
    "blog": "hf.co/mradermacher/gemma-4-12B-it-faithful-i1-GGUF:i1-Q4_K_M",
    # Alibaba's Qwen3.5 9B (Apache 2.0).
    "writer": "qwen3.5:9b",
    # Our own, version 2: Qwen3-4B tuned on 515 papers from 39 subjects to summarize them plainly and label every claim.
    # Used for papers instead of "paper" when the reader asks for it on the site. See OURS.
    "summarizer": "paper-summarizer-v2",
    # Reads what the reader typed. Alibaba's Qwen3.5 4B (Apache 2.0), a 3.4 GB download.
    "reader": "qwen3.5:4b",
}
# Our own model is not in Ollama's library, so it is attached to a release on GitHub. A release only takes files
# up to 2 GB, so it is in two halves.
OURS = "https://github.com/ivantorriani/literature-scraper/releases/download/paper-summarizer-v2/"
OURS_FILES = ["paper-summarizer-v2.gguf.1", "paper-summarizer-v2.gguf.2"]
OURS_SHA256 = "4e0dc53622d245d5cd0ba0e6cfbefefc885d2fa5697d1ff01343918c90924894"
CONTEXT = 16384  # tokens the model can hold, including its answer
MOST_WORDS = 8000  # longer articles are shortened to fit

# The paper model's own instructions, which it was trained with. They come from its Hugging Face page.
PAPER_PROMPT = Path(__file__).with_name("paper_prompt.txt")

# Our own model's instructions, the ones it was trained with. It answers under four headings and
# ends most paragraphs with [stated: "..."], [inferred] or [not stated].
SUMMARIZER_PROMPT = Path(__file__).with_name("summarizer_prompt.txt")
LABEL = re.compile(r"""\s*\[(?:stated:\s*["“].*?["”]|inferred|not stated)\]""", re.I | re.S)
BLOG_PROMPT = """Summarize the article below in 400 to 600 words, using only what the article says.
Write in your own words, as plain connected paragraphs, for someone who has not read it.
Start with the main point. Do not use headings, lists or quotes, and do not mention "the article".

Article:
"""


# How long each part of the write-up should be, for each length in pages: at least and at most how many words, and in how
# many paragraphs. The writer follows this loosely, so these were set by trying them on real articles.
LENGTHS = {
    0.5: {"background": (50, 70, "1 short paragraph"), "idea": (50, 70, "1 short paragraph"),
          "specifics": (70, 100, "1 short paragraph")},
    1: {"background": (130, 200, "2 short paragraphs"), "idea": (120, 180, "1 or 2 short paragraphs"),
        "specifics": (180, 280, "2 or 3 short paragraphs")},
    1.5: {"background": (170, 240, "3 paragraphs"), "idea": (150, 210, "2 paragraphs"),
          "specifics": (330, 450, "5 paragraphs")},
    2: {"background": (220, 300, "4 paragraphs"), "idea": (200, 260, "3 paragraphs"),
        "specifics": (500, 650, "8 paragraphs")},
    2.5: {"background": (260, 350, "5 paragraphs"), "idea": (240, 310, "4 paragraphs"),
          "specifics": (620, 780, "11 paragraphs")},
    3: {"background": (300, 400, "6 paragraphs"), "idea": (280, 360, "5 paragraphs"),
        "specifics": (720, 900, "15 paragraphs")},
}
MORE_WORDS = 4000  # of the article itself, shown to the writer when it needs more to go on than the draft
MORE_SPECIFICS = """Go through how it was done step by step, what it was compared with, each result that matters and what it means, and what is still unknown. If the article does not hold enough for this many words, write less. Never repeat yourself, and do not end by summing up. Stay as plain as in the first two parts: a name or term a newcomer would not know has to be explained or left out. """

PARTS = {"background": "BACKGROUND", "idea": "MAIN IDEA", "specifics": "SPECIFICS"}
WRITER_PROMPT = """You explain research to a smart reader who has no background in the subject.
Below are notes on one article, the article's opening, and extracts from pages it refers to.
Write three parts. Put each of these headings on a line of its own, exactly as shown:

BACKGROUND
{background}, at a very high level. Say what the problem is and why it matters to people, what was missing from earlier work, why the authors took it on, and why it is worth solving. Do not describe their solution yet.

MAIN IDEA
{idea}. Say what they made or found and how it works, in everyday words. No technical terms, no names of methods and no measurements. You may use one everyday comparison.

SPECIFICS
{specifics}. Say how it was done, the results that matter most, and the limits. {more}Explain each technical term in a few plain words the first time. Leave out names and numbers a newcomer would not miss.

Rules:
- Use only what is written below. If it does not say something, leave that out. Never guess.
- Copy numbers exactly as written.
- Use the extracts only for the background, and never credit the authors with someone else's work.
- Short, plain sentences. No lists, no bold, no "this article", nothing before or after the three parts.
"""
def write_up(kind, text, related, summarizer=False, pages=1):
    """The article explained in three parts: {"background": [paragraphs], "idea": [...], "specifics": [...]}.

    `related` holds extracts from pages the article refers to, for the background.
    `summarizer` drafts papers with our own model instead of the general paper one. Everything after
    the draft is the same either way, so the digest reads as it always has.
    `pages` is how long the write-up should be, one of LENGTHS. A short article gets a shorter one.
    """
    pages = _fitting(pages, text)
    draft, context = _draft(kind, _shorten(text), summarizer)
    if pages > 1:
        article = ["THE ARTICLE ITSELF", _shorten(text, MORE_WORDS)]
    else:
        article = ["OPENING OF THE ARTICLE", " ".join(text.split()[:500])]
    notes = "\n\n".join(["NOTES", *draft, *context, *article])
    if related:
        notes += "\n\nEXTRACTS FROM PAGES IT REFERS TO\n\n" + "\n\n".join(related)
    lengths = {part: f"{least} to {most} words in {shape}" for part, (least, most, shape) in LENGTHS[pages].items()}
    prompt = WRITER_PROMPT.format(**lengths, more=MORE_SPECIFICS if pages > 1 else "")
    for seed in (1, 2):
        parts = _parts(_ask("writer", f"{prompt}\n{notes}", think=False, seed=seed))
        parts = {name: _without_new_numbers(paragraphs, notes) for name, paragraphs in parts.items()}
        if all(parts.values()):
            return parts
    print("  the rewrite was incomplete, so the draft is used", flush=True)
    return {"background": context, "idea": [], "specifics": draft}


def _fitting(pages, text):
    """The length to use for this article. Over 1 page, it must be at least half as long again as its write-up.

    Asked for 3 pages about a post of 1,200 words, the writer made up the difference by padding.
    """
    def most(length):
        return sum(words for _, words, _ in LENGTHS[length].values())
    fits = [length for length in LENGTHS if length <= pages and (length <= 1 or most(length) * 1.5 <= len(text.split()))]
    return max(fits)


def answer(prompt, form):
    """A small model's answer, as JSON text in the given form."""
    return _ask("reader", prompt, think=False, format=form)


def _parts(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    pieces = re.split(rf"^\W*({'|'.join(PARTS.values())})\b\W*$", text, flags=re.M | re.I)
    found = dict(zip([p.upper() for p in pieces[1::2]], pieces[2::2]))
    return {name: _paragraphs(found.get(heading, "")) for name, heading in PARTS.items()}


def _without_new_numbers(paragraphs, notes):
    """Drop sentences with a number the notes don't have: the model got it wrong or made it up."""
    def numbers(text):
        return {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)*", text)}
    known = numbers(notes)
    kept = [" ".join(s for s in re.split(r"(?<=[.!?])\s+", p) if numbers(s) <= known) for p in paragraphs]
    return [p for p in kept if p]


def _draft(kind, text, summarizer=False):
    """An accurate, technical summary and, for papers, what the model says led up to the work. Both are paragraphs."""
    if kind == "blog":
        return _paragraphs(_ask("blog", BLOG_PROMPT + text, think=False)), []
    if summarizer:
        try:
            return _our_draft(text)
        except Exception as error:  # better the usual model than no article
            print(f"  our own model failed, so the usual one is used: {type(error).__name__}: {error}", flush=True)
    # The model fills in a long form. Its summary and the background come near the start, so stop it soon after.
    # Starting the form for it, after an empty <think> block, keeps it from spending time thinking out loud.
    start = '{"article_classification": "SCIENTIFIC_TEXT", "reason": null, "summary": {"title": "'
    form = _ask("paper", stop=['"research_question_and_hypothesis"'], raw=True, prompt=(
        f"<|im_start|>system\n{PAPER_PROMPT.read_text()}<|im_end|>\n<|im_start|>user\n{text}<|im_end|>\n"
        f"<|im_start|>assistant\n<think>\n\n</think>\n\n{start}"))
    form = start + form
    summary = _paragraphs(_field(form, "executive_summary"))
    if not summary:
        raise ValueError(f"the model did not write a summary: {form[:200]!r}")
    return summary, _paragraphs(_field(form, "research_context"))


def _our_draft(text):
    """Our model's summary, as (what they did and found, what led up to it).

    It writes under # Goal, # Context, # Summary and # Conclusion. Goal and Context are the background;
    Summary and Conclusion are the work itself. The claim labels are dropped: the writer that comes next
    puts everything in its own words, so a label on a sentence it rewrites would no longer be true.
    """
    prompt = SUMMARIZER_PROMPT.read_text().replace("{paper}", text)
    answer = _ask("summarizer", f"<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n", raw=True)
    found = {}
    for piece in re.split(r"^#+\s*", answer, flags=re.M)[1:]:
        heading, _, body = piece.partition("\n")
        found[heading.strip().lower()] = LABEL.sub("", body)
    summary = _paragraphs(f"{found.get('summary', '')}\n\n{found.get('conclusion', '')}")
    if not summary:
        raise ValueError(f"our model did not write a summary: {answer[:200]!r}")
    return summary, _paragraphs(f"{found.get('goal', '')}\n\n{found.get('context', '')}")


def _shorten(text, most=MOST_WORDS):
    words = text.split()
    if len(words) <= most:
        return text
    return " ".join(words[:most - 1000]) + "\n[...]\n" + " ".join(words[-1000:])  # keep the conclusion


@lru_cache
def _download(kind):
    for attempt in range(40):  # Ollama may still be starting. If it hasn't by now, start it.
        try:
            urllib.request.urlopen(f"{OLLAMA}/version", timeout=5).close()
            break
        except OSError:
            if attempt == 10:
                subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1)
    print(f"  getting {MODELS[kind]}", flush=True)
    if kind == "summarizer":
        return _install_ours()
    answer = _post("pull", {"model": MODELS[kind], "stream": False}, timeout=1800)
    if answer.get("status") != "success":
        raise RuntimeError(f"the model could not be downloaded: {answer}")


def _install_ours():
    """Put the halves of our own model together and add it to Ollama, unless it is already there."""
    with urllib.request.urlopen(f"{OLLAMA}/tags", timeout=30) as response:
        if any(model["name"].split(":")[0] == MODELS["summarizer"] for model in json.load(response)["models"]):
            return
    with tempfile.TemporaryDirectory() as folder:
        file, digest = Path(folder) / "model.gguf", hashlib.sha256()
        with file.open("wb") as whole:
            for name in OURS_FILES:
                with urllib.request.urlopen(OURS + name, timeout=120) as half:
                    while piece := half.read(1 << 20):
                        whole.write(piece)
                        digest.update(piece)
        if digest.hexdigest() != OURS_SHA256:
            raise RuntimeError("our own model did not download correctly")
        (Path(folder) / "Modelfile").write_text(f"FROM {file}\n")
        subprocess.run(["ollama", "create", MODELS["summarizer"], "-f", f"{folder}/Modelfile"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _post(path, body, timeout):
    request = urllib.request.Request(f"{OLLAMA}/{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _ask(kind, prompt, stop=(), seed=1, **more):
    _download(kind)
    body = {"model": MODELS[kind], "prompt": prompt, "stream": False, **more,
            "keep_alive": "10m" if kind in ("writer", "reader") else 0,  # there is only room in memory for one model
            "options": {"temperature": 0.2, "seed": seed, "num_ctx": CONTEXT, "num_predict": 4000 if kind == "writer" else 2500, "stop": list(stop)}}
    answer = _post("generate", body, timeout=5400)
    seconds = {k: round(answer.get(k, 0) / 1e9) for k in ("load_duration", "prompt_eval_duration", "eval_duration")}
    print(f"  read {answer.get('prompt_eval_count')} tokens, wrote {answer.get('eval_count')}, {seconds}", flush=True)
    return answer["response"]


def _field(form, name):
    found = re.search(rf'"{name}"\s*:\s*("(?:[^"\\]|\\.)*")', form, re.S)
    return json.loads(found.group(1), strict=False) if found else ""


def _paragraphs(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = re.sub(r"\*\*|^#+ ", "", text, flags=re.M)
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]
