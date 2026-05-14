"""
Shared utilities used by all language-specific parsers.

Every function here works purely from BeautifulSoup/MediaWiki structure
and does not contain language-specific terminology.
"""
from __future__ import annotations

import re
from urllib.parse import unquote
from bs4 import BeautifulSoup, Tag

from modules.wiktionary.schemas import Translation, Example


class ParseError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.error_type = "PARSE_ERROR"


def find_language_section(
    content: Tag,
    lang_names: dict[str, str],
    language: str,
    homonym_index: int,
) -> Tag:
    """
    Locate the <section> block for a given language inside div.mw-parser-output.

    lang_names maps ISO code → display name used on that Wiktionary site
    (e.g. {"de": "Deutsch", "en": "Englisch"} for de.wiktionary.org).
    """
    target = lang_names.get(language, language.capitalize())

    matches: list[Tag] = []
    for section in content.find_all("section", recursive=False):
        h2 = section.find("div", class_="mw-heading2")
        if h2 and target in h2.get_text():
            matches.append(section)

    # Fallback: older flat H2 layout
    if not matches:
        for h2 in content.find_all("h2"):
            if target in h2.get_text():
                wrapper = BeautifulSoup("", "lxml").new_tag("div")
                for sibling in h2.next_siblings:
                    if isinstance(sibling, Tag) and sibling.name == "h2":
                        break
                    wrapper.append(sibling.__copy__())
                matches.append(wrapper)

    if not matches:
        raise ParseError(f"Language section '{target}' not found on this page")
    if homonym_index >= len(matches):
        raise ParseError(
            f"homonym_index={homonym_index} out of range "
            f"({len(matches)} section(s) for '{target}')"
        )
    return matches[homonym_index]


def find_pos_section(lang_section: Tag) -> Tag:
    """Return the first POS subsection, or the whole lang section if none."""
    subs = lang_section.find_all("section", recursive=False)
    return subs[0] if subs else lang_section


def extract_ipa(section: Tag) -> str | None:
    """Extract IPA transcription. span.ipa (modern) or span.IPA (legacy)."""
    span = section.find("span", class_="ipa")
    if span:
        return span.get_text(strip=True)
    span = section.find("span", class_="IPA")
    if span:
        return span.get_text(strip=True)
    return None


def extract_translations(
    section: Tag,
    translation_langs: list[str],
    heading_keywords: tuple[str, ...] = ("bersetzungen", "ranslation"),
) -> dict[str, list[Translation]]:
    """
    Extract translations from div.printNav blocks following the translations heading.

    Arrow links → https://XX.wiktionary.org/wiki/Special:Search/word
    heading_keywords: substrings to match against the section heading text.
    """
    target = set(translation_langs)
    result: dict[str, list[Translation]] = {}

    trans_heading: Tag | None = None
    for hdiv in section.find_all("div", class_="mw-heading"):
        text = hdiv.get_text()
        if any(kw in text for kw in heading_keywords):
            trans_heading = hdiv
            break
    if not trans_heading:
        return result

    for print_div in trans_heading.find_next_siblings("div", class_="printNav"):
        for table in print_div.find_all("table"):
            for a in table.find_all("a"):
                href = a.get("href", "")
                if "wiktionary.org/wiki/Special:Search/" not in href:
                    continue
                try:
                    lang_code = href.split("//")[1].split(".")[0]
                except IndexError:
                    continue
                if lang_code not in target:
                    continue
                word = unquote(href.split("/Special:Search/")[-1]).strip()
                if not word:
                    continue
                bucket = result.setdefault(lang_code, [])
                if not any(t.text == word for t in bucket):
                    bucket.append(Translation(text=word, link=href))

    return result


def extract_examples(
    section: Tag,
    keyword: str,
    lang_field: str,
    max_count: int = 3,
) -> list[Example]:
    """
    Extract example sentences.

    keyword  — heading text to locate the block ("Beispiele", "Examples", …)
    lang_field — which Example field to populate ("de", "en", "ru", …)
    """
    examples: list[Example] = []
    for p in section.find_all("p"):
        if keyword in p.get_text(strip=True):
            dl = p.find_next_sibling("dl")
            if dl:
                for dd in dl.find_all("dd"):
                    text = re.sub(r"^\[\d+\]\s*", "", dd.get_text(separator=" ", strip=True))
                    text = re.sub(r"\s+", " ", text).strip()
                    if len(text) >= 5:
                        examples.append(Example(**{lang_field: text}))
                    if len(examples) >= max_count:
                        break
            break
    return examples
