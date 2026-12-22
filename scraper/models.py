"""Runs the two specialist summarization models: one for papers, one for blog posts."""
import re
from functools import lru_cache

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

MODELS = {  # name and the longest input it can read, in tokens
    "paper": ("allenai/led-large-16384-arxiv", 4096),
    "blog": ("facebook/bart-large-cnn", 1024),
}
TOKENS_PER_WORD = 1.35


@lru_cache(maxsize=2)
def _load(kind):
    name, limit = MODELS[kind]
    return AutoTokenizer.from_pretrained(name), AutoModelForSeq2SeqLM.from_pretrained(name).eval(), limit


def summarize(kind, text, low, high):
    tokenizer, model, limit = _load(kind)
    inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=limit)
    if kind == "paper":  # this model needs to be told which words may look at the whole text
        attention = torch.zeros_like(inputs["input_ids"])
        attention[:, 0] = 1
        inputs["global_attention_mask"] = attention
    with torch.no_grad():
        output = model.generate(**inputs, num_beams=4, no_repeat_ngram_size=3, length_penalty=2.0,
                                min_length=int(low * TOKENS_PER_WORD), max_length=int(high * TOKENS_PER_WORD) + 1)
    return tidy(tokenizer.decode(output[0], skip_special_tokens=True))


def tidy(text):
    """The paper model writes in lowercase with stray spaces and leftover markup. Clean that up."""
    text = re.split(r"_\s*\n?\s*introduction", text, flags=re.I)[0]  # past this point it starts inventing a new paper
    text = " ".join(text.split())
    text = re.sub(r"\s+([.,;:!?)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = text.replace("$", "").replace(r"\times", "×").replace(r"\%", "%")
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if "@x" not in s and re.search(r"\w", s)]
    if len(sentences) > 1 and not re.search(r"[.!?]$", sentences[-1]):
        sentences.pop()  # cut off mid-sentence by the length limit
    return " ".join(s[0].upper() + s[1:] for s in sentences)
