"""
Wiktionary parser entry point.

Dispatches to the language-specific module under languages/.
Public API is unchanged: parse() + ParseError.
"""
from __future__ import annotations

from modules.wiktionary.languages.base import ParseError
from modules.wiktionary.languages import get_language_parser
from modules.wiktionary.schemas import WordStatic, WordDynamic

__all__ = ["parse", "ParseError"]


def parse(
    html: str,
    lemma: str,
    language: str,
    translation_langs: list[str],
    homonym_index: int,
    url: str,
) -> tuple[WordStatic, WordDynamic]:
    lang_parser = get_language_parser(language)
    return lang_parser.parse(html, lemma, language, translation_langs, homonym_index, url)
