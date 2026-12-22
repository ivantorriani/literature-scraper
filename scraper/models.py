"""Runs the two summarization models through Ollama: one for papers, one for blog posts.

Ollama must be installed. Each model is about 8 GB and is downloaded the first time it is used.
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


def summarize(kind, text):
    """A list of paragraphs summarizing the article."""
    text = _shorten(text)
    if kind == "blog":
        return _paragraphs(_ask("blog", BLOG_PROMPT + text, think=False))
    # The model fills in a long form. Its summary comes near the start, so stop it soon after.
    # Starting the form for it, after an empty <think> block, keeps it from spending time thinking out loud.
    start = '{"article_classification": "SCIENTIFIC_TEXT", "reason": null, "summary": {"title": "'
    form = _ask("paper", stop=['"research_context"'], raw=True, prompt=(
        f"<|im_start|>system\n{PAPER_PROMPT.read_text()}<|im_end|>\n<|im_start|>user\n{text}<|im_end|>\n"
        f"<|im_start|>assistant\n<think>\n\n</think>\n\n{start}"))
    return _paragraphs(_field(start + form, "executive_summary"))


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


def _ask(kind, prompt, stop=(), **more):
    _download(kind)
    body = {"model": MODELS[kind], "prompt": prompt, "stream": False, **more,
            "options": {"temperature": 0.2, "seed": 1, "num_ctx": CONTEXT, "num_predict": 2500, "stop": list(stop)}}
    answer = _post("generate", body, timeout=5400)
    seconds = {k: round(answer.get(k, 0) / 1e9) for k in ("load_duration", "prompt_eval_duration", "eval_duration")}
    print(f"  read {answer.get('prompt_eval_count')} tokens, wrote {answer.get('eval_count')}, {seconds}", flush=True)
    return answer["response"]


def _field(form, name):
    found = re.search(rf'"{name}"\s*:\s*("(?:[^"\\]|\\.)*")', form, re.S)
    text = json.loads(found.group(1), strict=False) if found else ""
    if not text:
        raise ValueError(f"the model did not write a summary: {form[:200]!r}")
    return text


def _paragraphs(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = re.sub(r"\*\*|^#+ ", "", text, flags=re.M)
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]
