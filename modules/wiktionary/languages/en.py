"""
English (en.wiktionary.org) parser — stub.

en.wiktionary.org uses a different page structure from de.wiktionary.org:
  - Language sections use plain H2 headings, not <section> elements
  - POS headings are in English ("Noun", "Verb", "Adjective" …)
  - No wikitable inflection tables; conjugation is in separate templates
  - Translation sections use "Translations" heading with {{trans-*}} templates

Full implementation is pending; this stub extracts IPA and translations only.
"""
from __future__ import annotations

from bs4 import BeautifulSoup

from modules.wiktionary.languages.base import (
    ParseError,
    find_language_section,
    find_pos_section,
    extract_ipa,
    extract_translations,
    extract_examples,
)
from modules.wiktionary.schemas.base import WordStatic
from modules.wiktionary.schemas.de import DeWordDynamic

_LANG_NAMES: dict[str, str] = {
    "de": "German",
    "en": "English",
    "ru": "Russian",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
    "pl": "Polish",
    "tr": "Turkish",
    "nl": "Dutch",
    "sv": "Swedish",
    "pt": "Portuguese",
    "cs": "Czech",
}

_POS_MAP: list[tuple[str, str]] = [
    ("Noun", "Substantiv"),
    ("Verb", "Verb"),
    ("Adjective", "Adjektiv"),
    ("Adverb", "Adverb"),
    ("Preposition", "Präposition"),
    ("Pronoun", "Pronomen"),
    ("Conjunction", "Konjunktion"),
    ("Interjection", "Interjektion"),
    ("Article", "Artikel"),
    ("Numeral", "Numerale"),
]


def parse(
    html: str,
    lemma: str,
    language: str,
    translation_langs: list[str],
    homonym_index: int,
    url: str,
) -> tuple[WordStatic, DeWordDynamic]:
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one("div.mw-parser-output")
    if not content:
        raise ParseError("mw-parser-output not found")

    lang_section = find_language_section(content, _LANG_NAMES, language, homonym_index)
    pos_section = find_pos_section(lang_section)

    pos = _extract_part_of_speech(pos_section)
    ipa = extract_ipa(pos_section)
    translations = extract_translations(
        pos_section,
        translation_langs,
        heading_keywords=("ranslation",),
    )
    examples = extract_examples(pos_section, keyword="Example", lang_field="en")

    static = WordStatic(lemma=lemma, language=language, part_of_speech=pos)
    dynamic = DeWordDynamic(ipa=ipa, examples=examples, translations=translations, url=url)

    return static, dynamic


def _extract_part_of_speech(section: Tag) -> str:
    from bs4 import Tag
    h3 = section.find("div", class_="mw-heading3")
    if h3:
        text = h3.get_text(strip=True)
        text_lower = text.lower()
        for label, value in _POS_MAP:
            if label.lower() in text_lower:
                return value
    return "no data"
