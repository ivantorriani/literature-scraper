"""Runs the models through Ollama, on this machine: nothing is sent to an AI service.

A specialist model drafts an accurate summary, one for papers and one for blog posts. Then a general model
rewrites the draft for someone with no computer science background. It also turns the reader's request into search terms.
Ollama must be installed. Each model is 7 to 9 GB and is downloaded the first time it is used.
"""
import json
import re
import subprocess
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
}
CONTEXT = 16384  # tokens the model can hold, including its answer
MOST_WORDS = 8000  # longer articles are shortened to fit

# The paper model's own instructions, which it was trained with. They come from its Hugging Face page.
PAPER_PROMPT = Path(__file__).with_name("paper_prompt.txt")
BLOG_PROMPT = """Summarize the article below in 400 to 600 words, using only what the article says.
Write in your own words, as plain connected paragraphs, for someone who has not read it.
Start with the main point. Do not use headings, lists or quotes, and do not mention "the article".

Article:
"""


PARTS = {"background": "BACKGROUND", "idea": "MAIN IDEA", "specifics": "SPECIFICS"}
WRITER_PROMPT = """You explain research to a smart reader who has no computer science background.
Below are notes on one article, the article's opening, and extracts from pages it refers to.
Write three parts. Put each of these headings on a line of its own, exactly as shown:

BACKGROUND
130 to 200 words in 2 short paragraphs, at a very high level. Say what the problem is and why it matters to people, what was missing from earlier work, why the authors took it on, and why it is worth solving. Do not describe their solution yet.

MAIN IDEA
120 to 180 words in 1 or 2 short paragraphs. Say what they made or found and how it works, in everyday words. No technical terms, no names of methods and no measurements. You may use one everyday comparison.

SPECIFICS
180 to 280 words in 2 or 3 short paragraphs. Say how it was done, the results that matter most, and the limits. Explain each technical term in a few plain words the first time. Leave out names and numbers a newcomer would not miss.

Rules:
- Use only what is written below. If it does not say something, leave that out. Never guess.
- Copy numbers exactly as written.
- Use the extracts only for the background, and never credit the authors with someone else's work.
- Short, plain sentences. No lists, no bold, no "this article", nothing before or after the three parts.
"""
TERMS_PROMPT = """Someone described what they want to read about today. List search terms for finding matching research papers and tech blog posts.
Give 5 to 12 terms, one per line, lowercase, 1 to 3 words each: every subject they named, and other common names for those same subjects.
Each term must make sense on its own. Keep phrases whole: "speech recognition", never just "recognition".
Leave out words that fit almost any article, such as "ai", "model", "research" or "technology".
If they say they do not want a subject, put it on its own line starting with NOT.
Do not add subjects they did not ask for. Write nothing except the terms.

What they wrote:
"""


def write_up(kind, text, related):
    """The article explained in three parts: {"background": [paragraphs], "idea": [...], "specifics": [...]}.

    `related` holds extracts from pages the article refers to, for the background.
    """
    draft, context = _draft(kind, _shorten(text))
    notes = "\n\n".join(["NOTES", *draft, *context, "OPENING OF THE ARTICLE", " ".join(text.split()[:500])])
    if related:
        notes += "\n\nEXTRACTS FROM PAGES IT REFERS TO\n\n" + "\n\n".join(related)
    for seed in (1, 2):
        parts = _parts(_ask("writer", f"{WRITER_PROMPT}\n{notes}", think=False, seed=seed))
        parts = {name: _without_new_numbers(paragraphs, notes) for name, paragraphs in parts.items()}
        if all(parts.values()):
            return parts
    print("  the rewrite was incomplete, so the draft is used", flush=True)
    return {"background": context, "idea": [], "specifics": draft}


def search_terms(request):
    return re.sub(r"<think>.*?</think>", "", _ask("writer", TERMS_PROMPT + request, think=False), flags=re.S).splitlines()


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


def _draft(kind, text):
    """An accurate, technical summary and, for papers, what the model says led up to the work. Both are paragraphs."""
    if kind == "blog":
        return _paragraphs(_ask("blog", BLOG_PROMPT + text, think=False)), []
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


def _shorten(text):
    words = text.split()
    if len(words) <= MOST_WORDS:
        return text
    return " ".join(words[:MOST_WORDS - 1000]) + "\n[...]\n" + " ".join(words[-1000:])  # keep the conclusion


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
    answer = _post("pull", {"model": MODELS[kind], "stream": False}, timeout=1800)
    if answer.get("status") != "success":
        raise RuntimeError(f"the model could not be downloaded: {answer}")


def _post(path, body, timeout):
    request = urllib.request.Request(f"{OLLAMA}/{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _ask(kind, prompt, stop=(), seed=1, **more):
    _download(kind)
    body = {"model": MODELS[kind], "prompt": prompt, "stream": False, **more,
            "keep_alive": "10m" if kind == "writer" else 0,  # there is only room in memory for one model
            "options": {"temperature": 0.2, "seed": seed, "num_ctx": CONTEXT, "num_predict": 2500, "stop": list(stop)}}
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
