"""
Build a word-form → (lemma, upos, features) lookup index from a sentences corpus.
Processes sentences with spaCy in context for accurate POS tagging.
"""

import json
import logging
import sys
import time
from collections import Counter, defaultdict
from itertools import islice
from pathlib import Path

import spacy

logger = logging.getLogger(__name__)

ACCEPTED_UPOS = {
    "NOUN", "PROPN", "VERB", "AUX",
    "ADJ", "ADV", "PART",
    "ADP", "DET",
    "CCONJ", "SCONJ",
    "PRON",
    "INTJ",
    "NUM",
}

LANG_MODELS = {
    "de": "de_zdl_lg",
    # "ru": "ru_core_news_lg",
    # "en": "en_core_web_lg",
}


# --------------------------------------------------------------------------- #
# GPU                                                                          #
# --------------------------------------------------------------------------- #

def _try_enable_gpu() -> bool:
    try:
        import cupy  # noqa: F401
        activated = spacy.prefer_gpu()
        if activated:
            logger.info("GPU enabled.")
        else:
            logger.info("spacy.prefer_gpu() returned False — running on CPU.")
        return bool(activated)
    except ImportError:
        logger.info("cupy not installed — running on CPU.")
        return False


# --------------------------------------------------------------------------- #
# I/O helpers                                                                  #
# --------------------------------------------------------------------------- #

def _count_lines(path: str) -> int:
    n = 0
    with open(path, "rb") as f:
        for _ in f:
            n += 1
    return n


def _read_sentences(path: str):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t", 1)
            yield parts[1] if len(parts) == 2 else parts[0]


def _fmt_time(seconds: float) -> str:
    if seconds < 0 or seconds != seconds:  # negative or NaN
        return "--:--"
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {sec:02d}s"
    return f"{m:02d}m {sec:02d}s"


# --------------------------------------------------------------------------- #
# Core                                                                         #
# --------------------------------------------------------------------------- #

def build(
    sentences_path: str,
    lang: str,
    output_path: str,
    batch_size: int = 1000,
    report_every: int = 10_000,
    max_sentences: int = 0,
    use_gpu: bool = True,
) -> None:
    model_name = LANG_MODELS.get(lang)
    if not model_name:
        raise ValueError(f"No spaCy model configured for language '{lang}'")

    if use_gpu:
        _try_enable_gpu()

    logger.info("Loading spaCy model %s...", model_name)
    nlp = spacy.load(model_name, disable=["parser", "ner", "senter"])
    logger.info("Model loaded.")

    # Count total for ETA (fast — just scans newlines)
    print("  Counting sentences...", flush=True)
    total_in_file = _count_lines(sentences_path)
    total_expected = min(total_in_file, max_sentences) if max_sentences else total_in_file
    print(f"  Sentences in file : {total_in_file:,}", flush=True)
    if max_sentences:
        print(f"  Processing limit  : {max_sentences:,}", flush=True)
    print(flush=True)

    pos_counts: dict[str, Counter] = defaultdict(Counter)
    features_store: dict[tuple, dict] = {}

    sentences_gen = _read_sentences(sentences_path)
    if max_sentences:
        sentences_gen = islice(sentences_gen, max_sentences)

    total_done = 0
    start_time = time.monotonic()
    batch: list[str] = []

    for sentence in sentences_gen:
        batch.append(sentence)
        if len(batch) < batch_size:
            continue

        _process_batch(nlp, batch, pos_counts, features_store)
        total_done += len(batch)
        batch = []

        if total_done % report_every == 0:
            _report(total_done, total_expected, len(pos_counts), start_time)

    if batch:
        _process_batch(nlp, batch, pos_counts, features_store)
        total_done += len(batch)

    _report(total_done, total_expected, len(pos_counts), start_time, final=True)

    # Build and save index
    print("\n  Building final index...", flush=True)
    index: dict[str, dict] = {}
    for form, counter in pos_counts.items():
        (lemma, upos), count = counter.most_common(1)[0]
        features = features_store.get((form, lemma, upos), {})
        index[form] = {"lemma": lemma, "upos": upos, "features": features, "count": count}

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))

    elapsed = time.monotonic() - start_time
    print(
        f"\n  Done. {len(index):,} unique forms from {total_done:,} sentences"
        f" in {_fmt_time(elapsed)}"
        f"\n  Saved → {output_path}\n",
        flush=True,
    )
    logger.info("Index saved: %d unique forms → %s", len(index), output_path)


def _process_batch(nlp, texts, pos_counts, features_store):
    for doc in nlp.pipe(texts, batch_size=256):
        for token in doc:
            upos = token.pos_
            if upos not in ACCEPTED_UPOS:
                continue
            form = token.text
            lemma = token.lemma_
            if upos == "PROPN" and form and form[0].isupper() and lemma and lemma[0].islower():
                lemma = lemma.capitalize()
            pos_counts[form][(lemma, upos)] += 1
            key = (form, lemma, upos)
            if key not in features_store:
                morph = token.morph.to_dict()
                features_store[key] = {
                    "lang": "de", "source": "spacy", "tag": token.tag_,
                    **({"morph": morph} if morph else {}),
                }


def _report(done: int, total: int, unique_forms: int, start: float, final: bool = False):
    elapsed = time.monotonic() - start
    rate = done / elapsed if elapsed > 0 else 0
    pct = done / total * 100 if total else 0
    remaining = (total - done) / rate if rate and not final else 0
    eta = f"ETA {_fmt_time(remaining)}" if not final else f"total {_fmt_time(elapsed)}"

    bar_width = 30
    filled = int(bar_width * pct / 100)
    bar = "█" * filled + "░" * (bar_width - filled)

    line = (
        f"  [{bar}] {pct:5.1f}%"
        f"  {done:>9,}/{total:,} sent"
        f"  {rate:,.0f} sent/s"
        f"  {unique_forms:,} forms"
        f"  {eta}"
    )
    end = "\n" if final else "\r"
    print(line, end=end, flush=True)
