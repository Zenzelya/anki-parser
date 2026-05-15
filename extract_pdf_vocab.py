#!/usr/bin/env python3
"""
Extract German words from vocabulary PDF (e.g. 68532-vocabulary-list-by-topic.pdf).
Outputs a Leipzig-compatible TSV: <index>\t<word>\t1
so it can be used as --freq-file seed for wiki:import coverage checks.

Usage:
    python extract_pdf_vocab.py <input.pdf> [output.tsv]

If output.tsv is omitted, prints to stdout.
"""
import re
import sys
from pathlib import Path

try:
    import pdfplumber
except ImportError:
    print("Install pdfplumber first:  pip install pdfplumber", file=sys.stderr)
    sys.exit(1)


# German word: starts with letter (possibly capital for nouns), may contain hyphens
_GERMAN_WORD_RE = re.compile(r"^[\p{L}][\p{L}\-]*$", re.UNICODE)
# Simpler fallback without regex Unicode property (works in most cases)
_WORD_RE = re.compile(r"^[A-Za-zÄäÖöÜüß][A-Za-zÄäÖöÜüß\-]*$")


def _is_german_word(token: str) -> bool:
    return bool(_WORD_RE.match(token)) and len(token) >= 2


def extract_words(pdf_path: str) -> list[str]:
    seen: set[str] = set()
    words: list[str] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                # Each line may be "German  English" or just "German"
                # Take only the first token (left column = German)
                tokens = line.split()
                if not tokens:
                    continue
                candidate = tokens[0].strip("()[].,;:!?\"'")
                if _is_german_word(candidate) and candidate not in seen:
                    seen.add(candidate)
                    words.append(candidate)

    return words


def main() -> None:
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <input.pdf> [output.tsv]", file=sys.stderr)
        sys.exit(1)

    pdf_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else None

    if not Path(pdf_path).exists():
        print(f"File not found: {pdf_path}", file=sys.stderr)
        sys.exit(1)

    words = extract_words(pdf_path)
    print(f"Extracted {len(words)} unique German words.", file=sys.stderr)

    lines = [f"{i + 1}\t{w}\t1" for i, w in enumerate(words)]
    output = "\n".join(lines) + "\n"

    if out_path:
        Path(out_path).write_text(output, encoding="utf-8")
        print(f"Written to {out_path}", file=sys.stderr)
    else:
        sys.stdout.write(output)


if __name__ == "__main__":
    main()
