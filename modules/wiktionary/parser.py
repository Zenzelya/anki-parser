"""
Wiktionary HTML parser for de.wiktionary.org.

Strategy:
1. Parse the full page DOM with lxml via BeautifulSoup.
2. Find the target language section (H2) by homonym_index.
3. Within that section extract: part_of_speech, IPA, flexion table,
   translations for requested languages.
4. Return WordStatic + WordDynamic dicts (not yet validated).
"""
from __future__ import annotations

import re
from bs4 import BeautifulSoup, Tag

from modules.wiktionary.schemas import (
    WordStatic,
    WordDynamic,
    FlexionVerbEntry,
    FlexionNoun,
    FlexionCase,
    FlexionCaseForm,
    Translation,
    Example,
)

# ── Constants ──────────────────────────────────────────────────────────────────

# German Wiktionary labels for parts of speech
_POS_LABELS: dict[str, str] = {
    "Verb": "Verb",
    "Substantiv": "Substantiv",
    "Adjektiv": "Adjektiv",
    "Adverb": "Adverb",
    "Pronomen": "Pronomen",
    "Artikel": "Artikel",
    "Präposition": "Präposition",
    "Konjunktion": "Konjunktion",
    "Interjektion": "Interjektion",
    "Numerale": "Numerale",
}

# Map ISO code → Wiktionary language name (German labels on de.wiktionary.org)
_LANG_NAMES: dict[str, str] = {
    "de": "Deutsch",
    "en": "Englisch",
    "ru": "Russisch",
    "fr": "Französisch",
    "es": "Spanisch",
    "it": "Italienisch",
    "pl": "Polnisch",
    "tr": "Türkisch",
}

# Wiktionary ISO code for translation sections
_WIKTIONARY_LANG_CODE: dict[str, str] = {
    "de": "de",
    "en": "en",
    "ru": "ru",
    "fr": "fr",
    "es": "es",
    "it": "it",
}

_GENDER_MAP: dict[str, str] = {
    "m": "maskulin",
    "f": "feminin",
    "n": "neutrum",
    "Maskulinum": "maskulin",
    "Femininum": "feminin",
    "Neutrum": "neutrum",
}

_NOUN_CASES = ["Nominativ", "Genitiv", "Dativ", "Akkusativ"]

_VERB_TENSES = {
    "Präsens": "Präsens",
    "Präteritum": "Präteritum",
    "Konjunktiv I": "Konjunktiv I",
    "Konjunktiv II": "Konjunktiv II",
    "Imperativ": "Imperativ",
    "Partizip I": "Partizip I",
    "Partizip II": "Partizip II",
    "Infinitiv": "Infinitiv",
}

_PRONOUNS_ORDER = ["ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie"]


class ParseError(Exception):
    """Raised when the HTML cannot be parsed (malformed page, missing section)."""
    def __init__(self, message: str):
        super().__init__(message)
        self.error_type = "PARSE_ERROR"


# ── Public entry point ─────────────────────────────────────────────────────────

def parse(
    html: str,
    lemma: str,
    language: str,
    translation_langs: list[str],
    homonym_index: int,
    url: str,
) -> tuple[WordStatic, WordDynamic]:
    """
    Parse Wiktionary HTML and return (WordStatic, WordDynamic).
    Raises ParseError if the target section is not found.
    """
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one("div.mw-parser-output")
    if not content:
        raise ParseError("mw-parser-output not found in page")

    section = _find_language_section(content, language, homonym_index)
    pos = _extract_part_of_speech(section)
    ipa = _extract_ipa(section)
    translations = _extract_translations(section, translation_langs)
    examples = _extract_examples(section)

    static = WordStatic(lemma=lemma, language=language, part_of_speech=pos)

    dynamic = WordDynamic(
        ipa=ipa,
        examples=examples,
        translations=translations,
        url=url,
    )

    _enrich_dynamic(dynamic, section, pos, lemma)

    return static, dynamic


# ── Section finder ─────────────────────────────────────────────────────────────

def _find_language_section(content: Tag, language: str, homonym_index: int) -> Tag:
    """
    Find the Nth language section for the target language.
    Returns a list of sibling tags that constitute the section.
    Raises ParseError if not found.
    """
    target_lang_name = _LANG_NAMES.get(language, language.capitalize())
    h2_tags = content.find_all("h2")

    matches: list[Tag] = []
    for h2 in h2_tags:
        text = h2.get_text(strip=True)
        if target_lang_name in text:
            matches.append(h2)

    if not matches:
        raise ParseError(
            f"Language section '{target_lang_name}' not found. "
            f"Available: {[h.get_text(strip=True) for h in h2_tags]}"
        )

    if homonym_index >= len(matches):
        raise ParseError(
            f"homonym_index={homonym_index} out of range, "
            f"found {len(matches)} section(s) for '{target_lang_name}'"
        )

    start_h2 = matches[homonym_index]

    # Collect siblings until the next H2
    section_tags = [start_h2]
    for sibling in start_h2.next_siblings:
        if isinstance(sibling, Tag) and sibling.name == "h2":
            break
        section_tags.append(sibling)

    # Create a wrapper tag for easy sub-searching
    wrapper = BeautifulSoup("", "lxml").new_tag("div")
    for tag in section_tags:
        wrapper.append(tag.__copy__())

    return wrapper


# ── Field extractors ──────────────────────────────────────────────────────────

def _extract_part_of_speech(section: Tag) -> str:
    """Extract part of speech from H3/H4 headers in the section."""
    for header in section.find_all(["h3", "h4"]):
        text = header.get_text(strip=True)
        for label in _POS_LABELS:
            if label in text:
                return _POS_LABELS[label]
    return "no data"


def _extract_ipa(section: Tag) -> str | None:
    """Extract first IPA transcription."""
    ipa_span = section.find("span", class_="IPA")
    if ipa_span:
        return ipa_span.get_text(strip=True)

    # Alternative: look for text containing IPA-like pattern
    for span in section.find_all("span"):
        text = span.get_text(strip=True)
        if text.startswith("/") and text.endswith("/"):
            return text

    return None


def _extract_translations(
    section: Tag,
    translation_langs: list[str],
) -> dict[str, list[Translation]]:
    """
    Extract translations for the requested languages.
    de.wiktionary.org stores translations in <dl>/<dd> lists grouped by
    language, with links to the target Wiktionary.
    """
    result: dict[str, list[Translation]] = {}

    for lang_code in translation_langs:
        translations = _extract_translations_for_lang(section, lang_code)
        if translations:
            result[lang_code] = translations

    return result


def _extract_translations_for_lang(section: Tag, lang_code: str) -> list[Translation]:
    """Find translations for a specific language code."""
    translations: list[Translation] = []
    lang_name = _LANG_NAMES.get(lang_code, "")

    # Look for translation tables or DL sections
    # de.wiktionary.org uses: <dt>Übersetzungen</dt> followed by <dd> with language links
    for dl in section.find_all("dl"):
        dt = dl.find("dt")
        if not dt:
            continue

        dt_text = dt.get_text(strip=True)
        if "Übersetzung" not in dt_text and "Überset" not in dt_text:
            continue

        # Find the DD for this language
        for dd in dl.find_all("dd"):
            dd_text = dd.get_text()
            # Check if this DD mentions the target language
            if lang_name and lang_name not in dd_text:
                continue

            # Extract linked words
            for link in dd.find_all("a"):
                href = link.get("href", "")
                text = link.get_text(strip=True)
                if not text or text in ("·", ",", ";"):
                    continue

                # Build link to the target language Wiktionary
                target_url = None
                if href.startswith("https://") and "wiktionary.org" in href:
                    target_url = href
                elif href.startswith("/wiki/"):
                    word = href[6:]
                    target_url = f"https://{lang_code}.wiktionary.org/wiki/{word}"

                if text and len(text) > 1:
                    translations.append(Translation(text=text, link=target_url))

    return translations


def _extract_examples(section: Tag) -> list[Example]:
    """Extract usage examples from Beispiele section."""
    examples: list[Example] = []

    for dl in section.find_all("dl"):
        dt = dl.find("dt")
        if not dt or "Beispiel" not in dt.get_text():
            continue

        for dd in dl.find_all("dd"):
            text = dd.get_text(strip=True)
            # Skip empty or very short examples
            if len(text) < 5:
                continue
            # Skip lines that look like citations (contain [N])
            if re.match(r"^\[\d+\]", text):
                # Strip citation numbers like [1] [2] from start
                text = re.sub(r"^\[\d+\]\s*", "", text)

            if text:
                examples.append(Example(de=text))
            if len(examples) >= 3:
                break

        if examples:
            break

    return examples


# ── Part-of-speech specific enrichment ────────────────────────────────────────

def _enrich_dynamic(dynamic: WordDynamic, section: Tag, pos: str, lemma: str) -> None:
    """Add part-of-speech specific fields to dynamic."""
    if pos == "Verb":
        _enrich_verb(dynamic, section, lemma)
    elif pos == "Substantiv":
        _enrich_noun(dynamic, section, lemma)
    elif pos in ("Adjektiv", "Adverb"):
        _enrich_adjective(dynamic, section)
    elif pos == "Präposition":
        _enrich_preposition(dynamic, section)


def _enrich_verb(dynamic: WordDynamic, section: Tag, lemma: str) -> None:
    """Extract verb-specific fields: auxiliary, separability, flexion table."""
    table = _find_flexion_table(section)
    if not table:
        return

    rows = table.find_all("tr")
    flexion_entries: list[FlexionVerbEntry] = []

    current_tense = "Präsens"
    is_separable = " " in lemma or any(
        lemma.startswith(p)
        for p in ("ab", "an", "auf", "aus", "ein", "mit", "nach", "vor", "zu")
    )
    dynamic.is_separable = is_separable
    dynamic.prefix = lemma.split("fahren")[0] if is_separable and "fahren" in lemma else None

    auxiliary = _extract_auxiliary(section)
    if auxiliary:
        dynamic.auxiliary_verb = auxiliary

    for row in rows:
        cells = row.find_all(["td", "th"])
        if not cells:
            continue

        header_cell = row.find("th")
        if header_cell:
            th_text = header_cell.get_text(strip=True)
            for tense_label in _VERB_TENSES:
                if tense_label in th_text:
                    current_tense = tense_label
                    break

        # Look for pronoun + form pattern
        if len(cells) >= 2:
            first = cells[0].get_text(strip=True)
            second = cells[1].get_text(strip=True) if len(cells) > 1 else ""

            pronoun = None
            form = None

            if first.lower() in ("ich", "du", "er", "sie", "es", "er/sie/es",
                                  "wir", "ihr", "sie/sie"):
                pronoun = first
                form = second
            elif current_tense == "Partizip II" and first:
                form = first

            if form and form != "–" and form != "-":
                entry = FlexionVerbEntry(
                    pronoun=pronoun,
                    full_form=form,
                    tense=current_tense,
                    html=f"<span>{form}</span>",
                )
                flexion_entries.append(entry)

    if flexion_entries:
        dynamic.flexion = flexion_entries


def _enrich_noun(dynamic: WordDynamic, section: Tag, lemma: str) -> None:
    """Extract noun-specific fields: gender, flexion table."""
    # Try to find gender from the H3/H4 header
    for header in section.find_all(["h3", "h4"]):
        text = header.get_text(strip=True)
        for marker, gender in [("m ", "maskulin"), (" m,", "maskulin"),
                                 ("f ", "feminin"), (" f,", "feminin"),
                                 ("n ", "neutrum"), (" n,", "neutrum"),
                                 ("Femininum", "feminin"), ("Maskulinum", "maskulin"),
                                 ("Neutrum", "neutrum")]:
            if marker in text:
                dynamic.gender = gender
                break

    table = _find_flexion_table(section)
    if not table:
        return

    rows = table.find_all("tr")
    noun_flexion: dict = {}

    for row in rows:
        cells = row.find_all(["td", "th"])
        if len(cells) < 3:
            continue

        case_text = cells[0].get_text(strip=True)
        case_key = None
        for case in _NOUN_CASES:
            if case in case_text:
                case_key = case
                break

        if not case_key:
            continue

        singular_text = cells[1].get_text(strip=True)
        plural_text = cells[2].get_text(strip=True) if len(cells) > 2 else ""

        # Extract article and form from "die Tasche" → article="die", form="Tasche"
        def split_article_form(text: str) -> tuple[str | None, str]:
            parts = text.split()
            articles = {"der", "die", "das", "dem", "den", "des"}
            if len(parts) >= 2 and parts[0].lower() in articles:
                return parts[0], " ".join(parts[1:])
            return None, text

        sg_article, sg_form = split_article_form(singular_text)
        pl_article, pl_form = split_article_form(plural_text)

        noun_flexion[case_key] = FlexionCase(
            singular=FlexionCaseForm(
                article=sg_article, form=sg_form,
                html=f"<span>{singular_text}</span>",
            ) if sg_form and sg_form != "–" else None,
            plural=FlexionCaseForm(
                article=pl_article, form=pl_form,
                html=f"<span>{plural_text}</span>",
            ) if pl_form and pl_form != "–" else None,
        )

    if noun_flexion:
        nom = noun_flexion.get("Nominativ")
        gen = noun_flexion.get("Genitiv")

        dynamic.noun_flexion = FlexionNoun(**noun_flexion)
        dynamic.plural = nom.plural.form if nom and nom.plural else None
        dynamic.genitiv_singular = (
            f"{gen.singular.article} {gen.singular.form}"
            if gen and gen.singular and gen.singular.article
            else None
        )


def _enrich_adjective(dynamic: WordDynamic, section: Tag) -> None:
    """Extract comparative/superlative forms."""
    table = _find_flexion_table(section)
    if not table:
        dynamic.is_comparable = False
        return

    # Check if the table has comparative form
    table_text = table.get_text()
    has_komparativ = "Komparativ" in table_text or "komparativ" in table_text.lower()
    dynamic.is_comparable = has_komparativ

    if has_komparativ:
        # Try to extract positiv/komparativ/superlativ
        rows = table.find_all("tr")
        for row in rows:
            cells = row.find_all(["td", "th"])
            if len(cells) >= 2:
                header = cells[0].get_text(strip=True)
                value = cells[1].get_text(strip=True)
                # Could build comparative_forms here if needed


def _enrich_preposition(dynamic: WordDynamic, section: Tag) -> None:
    """Extract governed case for prepositions."""
    section_text = section.get_text()
    cases_found = []

    for case in ("Dativ", "Akkusativ", "Genitiv"):
        if case in section_text:
            cases_found.append(case)

    if cases_found:
        dynamic.governed_case = cases_found
        dynamic.is_wechselpraposition = len(cases_found) >= 2


# ── Helpers ───────────────────────────────────────────────────────────────────

def _find_flexion_table(section: Tag) -> Tag | None:
    """Find the primary inflection table in a section."""
    # Try wikitable class first
    for table in section.find_all("table"):
        classes = table.get("class", [])
        if any(c in ("wikitable", "inflection-table", "hintergrundfarbe1") for c in classes):
            return table
    # Fallback: first table in section
    return section.find("table")


def _extract_auxiliary(section: Tag) -> str | None:
    """Extract auxiliary verb (haben/sein) from section text."""
    text = section.get_text()
    haben = "haben" in text.lower()
    sein = "sein" in text.lower()

    if haben and sein:
        return "haben, sein"
    if haben:
        return "haben"
    if sein:
        return "sein"
    return None
