"""
Parser for de.wiktionary.org pages.

Page structure (modern MediaWiki skin):
  div.mw-parser-output
    section                           ← "Siehe auch" intro, skip
    section                           ← language section, e.g. "fahren (Deutsch)"
      div.mw-heading.mw-heading2      ← language title
      section                         ← POS subsection, e.g. "Verb, unregelmäßig"
        div.mw-heading.mw-heading3    ← POS title
        table.wikitable               ← inflection table
        p / dl                        ← Bedeutungen, Aussprache, Beispiele …
        div.mw-heading.mw-heading4    ← "Übersetzungen"
        div.printNav                  ← per-meaning translation block
"""
from __future__ import annotations

import re
from urllib.parse import unquote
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
    ComparativeForms,
    ComparativeForm,
    ImperativeForms,
    ImperativeEntry,
    KonjunktivIIForms,
    KonjunktivIIEntry,
)

# ── Constants ──────────────────────────────────────────────────────────────────

_LANG_NAMES: dict[str, str] = {
    "de": "Deutsch",
    "en": "Englisch",
    "ru": "Russisch",
    "fr": "Französisch",
    "es": "Spanisch",
    "it": "Italienisch",
    "pl": "Polnisch",
    "tr": "Türkisch",
    "nl": "Niederländisch",
    "sv": "Schwedisch",
    "pt": "Portugiesisch",
    "cs": "Tschechisch",
}

# Order matters: check longer/more-specific labels first
_POS_MAP: list[tuple[str, str]] = [
    ("Substantiv", "Substantiv"),
    ("Adjektiv", "Adjektiv"),
    ("Präposition", "Präposition"),
    ("Pronomen", "Pronomen"),
    ("Konjunktion", "Konjunktion"),
    ("Interjektion", "Interjektion"),
    ("Numerale", "Numerale"),
    ("Adverb", "Adverb"),
    ("Artikel", "Artikel"),
    ("Verb", "Verb"),          # last: "Verb" is a substring of nothing above
]

# Tense labels used in the inflection table (longer first to avoid substring matches)
_TENSES: list[str] = [
    "Konjunktiv II",
    "Konjunktiv I",
    "Partizip II",
    "Partizip I",
    "Präteritum",
    "Präsens",
    "Imperativ",
    "Infinitiv",
]

_NOUN_CASES = ["Nominativ", "Genitiv", "Dativ", "Akkusativ"]

_GENDER_MAP: dict[str, str] = {
    "Femininum": "feminin",
    "Maskulinum": "maskulin",
    "Neutrum": "neutrum",
    "f": "feminin",
    "m": "maskulin",
    "n": "neutrum",
}


class ParseError(Exception):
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
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one("div.mw-parser-output")
    if not content:
        raise ParseError("mw-parser-output not found")

    lang_section = _find_language_section(content, language, homonym_index)
    pos_section = _find_pos_section(lang_section)

    pos = _extract_part_of_speech(pos_section)
    ipa = _extract_ipa(pos_section)
    translations = _extract_translations(pos_section, translation_langs)
    examples = _extract_examples(pos_section)

    static = WordStatic(lemma=lemma, language=language, part_of_speech=pos)
    dynamic = WordDynamic(ipa=ipa, examples=examples, translations=translations, url=url)

    _enrich_dynamic(dynamic, pos_section, pos, lemma)

    return static, dynamic


# ── Section navigation ─────────────────────────────────────────────────────────

def _find_language_section(content: Tag, language: str, homonym_index: int) -> Tag:
    target = _LANG_NAMES.get(language, language.capitalize())

    # Modern pages: each language wrapped in a <section>
    matches: list[Tag] = []
    for section in content.find_all("section", recursive=False):
        h2 = section.find("div", class_="mw-heading2")
        if h2 and target in h2.get_text():
            matches.append(section)

    # Fallback: old flat H2 layout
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


def _find_pos_section(lang_section: Tag) -> Tag:
    subs = lang_section.find_all("section", recursive=False)
    return subs[0] if subs else lang_section


# ── Field extractors ──────────────────────────────────────────────────────────

def _extract_part_of_speech(section: Tag) -> str:
    h3 = section.find("div", class_="mw-heading3")
    if h3:
        text = re.sub(r"\[.*?\]", "", h3.get_text()).strip()
        text_lower = text.lower()
        for label, value in _POS_MAP:
            if label.lower() in text_lower:
                return value
    return "no data"


def _extract_ipa(section: Tag) -> str | None:
    # Modern pages use class="ipa" (lowercase)
    span = section.find("span", class_="ipa")
    if span:
        return span.get_text(strip=True)
    # Older pages use class="IPA"
    span = section.find("span", class_="IPA")
    if span:
        return span.get_text(strip=True)
    return None


def _extract_translations(
    section: Tag,
    translation_langs: list[str],
) -> dict[str, list[Translation]]:
    target = set(translation_langs)
    result: dict[str, list[Translation]] = {}

    # Locate the "Übersetzungen" heading (mw-heading4)
    trans_heading: Tag | None = None
    for hdiv in section.find_all("div", class_="mw-heading"):
        if "Übersetzungen" in hdiv.get_text():
            trans_heading = hdiv
            break
    if not trans_heading:
        return result

    # Each meaning's translations sits in a div.printNav after the heading
    for print_div in trans_heading.find_next_siblings("div", class_="printNav"):
        for table in print_div.find_all("table"):
            for a in table.find_all("a"):
                href = a.get("href", "")
                # Arrow links point to the target-language Wiktionary search
                # e.g. https://en.wiktionary.org/wiki/Special:Search/drive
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


def _extract_examples(section: Tag) -> list[Example]:
    examples: list[Example] = []
    for p in section.find_all("p"):
        if "Beispiele" in p.get_text(strip=True):
            dl = p.find_next_sibling("dl")
            if dl:
                for dd in dl.find_all("dd"):
                    text = re.sub(r"^\[\d+\]\s*", "", dd.get_text(separator=" ", strip=True))
                    text = re.sub(r"\s+", " ", text).strip()
                    if len(text) >= 5:
                        examples.append(Example(de=text))
                    if len(examples) >= 3:
                        break
            break
    return examples


# ── POS enrichment ────────────────────────────────────────────────────────────

def _enrich_dynamic(
    dynamic: WordDynamic, section: Tag, pos: str, lemma: str
) -> None:
    if pos == "Verb":
        _enrich_verb(dynamic, section, lemma)
    elif pos == "Substantiv":
        _enrich_noun(dynamic, section)
    elif pos in ("Adjektiv", "Adverb"):
        _enrich_adjective(dynamic, section)
    elif pos == "Präposition":
        _enrich_preposition(dynamic, section)
    elif pos == "Pronomen":
        _enrich_pronomen(dynamic, section)


def _enrich_verb(dynamic: WordDynamic, section: Tag, lemma: str) -> None:
    # ── verb_type / regularity from heading ───────────────────────────────────
    h3 = section.find("div", class_="mw-heading3")
    if h3:
        heading = h3.get_text(separator=" ", strip=True)
        if "Modalverb" in heading:
            dynamic.verb_type = "Modalverb"
        elif "stark" in heading:
            dynamic.verb_type = "stark"
        elif "schwach" in heading:
            dynamic.verb_type = "schwach"
        if "unregelmäßig" in heading:
            dynamic.regularity = "unregelmäßig"
        elif re.search(r"(?<!un)regelmäßig", heading):
            dynamic.regularity = "regelmäßig"

    table = section.find("table", class_="wikitable")
    if not table:
        return

    flexion: list[FlexionVerbEntry] = []
    imperative_sg: str | None = None   # du-form
    imperative_pl: str | None = None   # ihr-form
    konjunktiv2_ich: str | None = None
    current_tense = "Präsens"
    expect_partizip_row = False

    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"])
        texts = [c.get_text(separator=" ", strip=True) for c in cells if c.get_text(strip=True)]
        if not texts:
            continue

        joined = " ".join(texts)

        if "Perfekt" in joined and ("PartizipII" in joined.replace(" ", "") or "Hilfsverb" in joined):
            expect_partizip_row = True
            continue

        if expect_partizip_row:
            expect_partizip_row = False
            if len(texts) >= 2:
                partizip, hilfsverb = texts[0], texts[1]
                if partizip and partizip not in ("–", "-", "—"):
                    flexion.append(FlexionVerbEntry(
                        pronoun=None,
                        full_form=partizip,
                        tense="Partizip II",
                        html=f"<span>{partizip}</span>",
                    ))
                if hilfsverb:
                    dynamic.auxiliary_verb = re.sub(r"\s*,\s*", ", ", hilfsverb).strip()
            continue

        if all(c.name == "th" for c in cells):
            continue

        if "weiteren Formen" in joined:
            continue

        tense_hit = _detect_tense(texts[0])
        if tense_hit:
            current_tense = tense_hit
            remaining = texts[1:]
            if len(remaining) == 2:
                pronoun, form = remaining[0], remaining[1]
                if current_tense == "Imperativ":
                    imperative_sg = _clean_imperative(form)
                elif current_tense == "Konjunktiv II":
                    konjunktiv2_ich = form if form not in ("–", "-", "—") else None
                else:
                    _append_verb_entry(flexion, pronoun, form, current_tense)
        elif len(texts) == 2:
            pronoun, form = texts[0], texts[1]
            if current_tense == "Imperativ":
                if "Plural" in pronoun:
                    imperative_pl = _clean_imperative(form)
            elif current_tense != "Konjunktiv II":
                _append_verb_entry(flexion, pronoun, form, current_tense)

    if flexion:
        dynamic.flexion = flexion

    # ── is_separable: detect from first Präsens form, not lemma ──────────────
    first_form = next((e.full_form for e in flexion if e.tense == "Präsens"), None)
    if first_form and " " in first_form:
        dynamic.is_separable = True
        dynamic.prefix = first_form.split()[-1]
    else:
        dynamic.is_separable = " " in lemma.strip()
        if dynamic.is_separable:
            dynamic.prefix = lemma.strip().split()[0]

    # ── imperative_forms ──────────────────────────────────────────────────────
    pfx = dynamic.prefix or ""
    if dynamic.is_separable and pfx:
        base = lemma[len(pfx):]              # "abfahren" → "fahren"
        wir_form = f"{base} wir {pfx}"
        sie_form = f"{base} Sie {pfx}"
    else:
        wir_form = f"{lemma} wir"
        sie_form = f"{lemma} Sie"

    # Build only when we have at least one explicit form (skip for Modalverben)
    if imperative_sg is not None or imperative_pl is not None:
        dynamic.imperative_forms = ImperativeForms(
            du=ImperativeEntry(form=imperative_sg, html=f"<span>{imperative_sg}</span>") if imperative_sg else None,
            ihr=ImperativeEntry(form=imperative_pl, html=f"<span>{imperative_pl}</span>") if imperative_pl else None,
            wir=ImperativeEntry(form=wir_form, html=f"<span>{wir_form}</span>"),
            Sie=ImperativeEntry(form=sie_form, html=f"<span>{sie_form}</span>"),
        )

    # ── konjunktiv_ii_forms ───────────────────────────────────────────────────
    if konjunktiv2_ich:
        dynamic.konjunktiv_ii_forms = _build_konjunktiv_ii(
            konjunktiv2_ich, pfx if dynamic.is_separable else None
        )


def _detect_tense(cell_text: str) -> str | None:
    normalized = cell_text.replace(" ", "")
    for t in _TENSES:
        if t in cell_text or t.replace(" ", "") in normalized:
            return t
    return None


def _append_verb_entry(
    flexion: list[FlexionVerbEntry],
    pronoun: str,
    form: str,
    tense: str,
) -> None:
    if not form or form in ("–", "-", "—"):
        return
    pronoun = re.sub(r",\s*", "/", pronoun)  # "er, sie, es" → "er/sie/es"
    flexion.append(FlexionVerbEntry(
        pronoun=pronoun,
        full_form=form,
        tense=tense,
        html=f"<span>{form}</span>",
    ))


def _clean_imperative(form: str) -> str | None:
    """'fahr ! fahre !' → 'fahr',  'fahre ab !' → 'fahre ab',  '—' → None."""
    if not form or form in ("–", "-", "—"):
        return None
    parts = [p.strip() for p in form.split("!") if p.strip()]
    return parts[0].strip() if parts else None


def _build_konjunktiv_ii(ich_form: str, sep_prefix: str | None) -> KonjunktivIIForms:
    """Derive all 6 Konjunktiv II persons from the ich-form (always ends in -e)."""
    suffix = ""
    base = ich_form
    if sep_prefix and ich_form.endswith(" " + sep_prefix):
        suffix = " " + sep_prefix
        base = ich_form[: -len(suffix)]

    stem = base[:-1] if base.endswith("e") else base

    def mk(ending: str) -> KonjunktivIIEntry:
        f = stem + ending + suffix
        return KonjunktivIIEntry(form=f, html=f"<span>{f}</span>")

    return KonjunktivIIForms(
        ich=mk("e"),
        du=mk("est"),
        er_sie_es=mk("e"),
        wir=mk("en"),
        ihr=mk("et"),
        sie_Sie=mk("en"),
    )


def _enrich_noun(dynamic: WordDynamic, section: Tag) -> None:
    h3 = section.find("div", class_="mw-heading3")
    if h3:
        heading = h3.get_text(strip=True)
        # Matches both "Substantiv, Neutrum" and "Substantiv,n"
        m = re.search(r"Substantiv\s*,\s*(\w+)", heading)
        if m:
            dynamic.gender = _GENDER_MAP.get(m.group(1))

    table = section.find("table", class_="wikitable")
    if not table:
        return

    noun_flexion: dict[str, FlexionCase] = {}
    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"])
        texts = [c.get_text(separator=" ", strip=True) for c in cells]
        if len(texts) < 2:
            continue

        case_key: str | None = None
        for case in _NOUN_CASES:
            if texts[0].startswith(case):
                case_key = case
                break
        if not case_key:
            continue

        sg = _parse_noun_form(texts[1] if len(texts) > 1 else "")
        pl = _parse_noun_form(texts[2] if len(texts) > 2 else "")
        noun_flexion[case_key] = FlexionCase(singular=sg, plural=pl)

    if not noun_flexion:
        return

    try:
        dynamic.noun_flexion = FlexionNoun(**noun_flexion)
    except Exception:
        pass

    nom = noun_flexion.get("Nominativ")
    gen = noun_flexion.get("Genitiv")
    if nom and nom.plural and nom.plural.form:
        dynamic.plural = nom.plural.form
    if gen and gen.singular:
        sg = gen.singular
        dynamic.genitiv_singular = (
            f"{sg.article} {sg.form}" if sg.article else sg.form
        )


def _parse_noun_form(text: str) -> FlexionCaseForm | None:
    if not text or text in ("–", "-", "—"):
        return None
    parts = text.split()
    articles = {"der", "die", "das", "dem", "den", "des"}
    if len(parts) >= 2 and parts[0].lower() in articles:
        return FlexionCaseForm(
            article=parts[0],
            form=" ".join(parts[1:]),
            html=f"<span>{text}</span>",
        )
    return FlexionCaseForm(article=None, form=text, html=f"<span>{text}</span>")


def _enrich_adjective(dynamic: WordDynamic, section: Tag) -> None:
    table = section.find("table", class_="wikitable")
    if not table:
        dynamic.is_comparable = False
        return

    rows = table.find_all("tr")
    # Header row: ["Positiv", "Komparativ", "Superlativ"]
    # Data row:   [positiv_form, komparativ_form, superlativ_form]
    header: list[str] = []
    data: list[str] = []
    for row in rows:
        cells = row.find_all(["td", "th"])
        texts = [c.get_text(separator=" ", strip=True) for c in cells]
        if not any(texts):
            continue
        if "Komparativ" in " ".join(texts):
            header = texts
        elif header and not data and len(texts) >= 2:
            data = texts

    dynamic.is_comparable = "Komparativ" in " ".join(header)

    if dynamic.is_comparable and data:
        def _cf(form: str) -> ComparativeForm | None:
            return ComparativeForm(form=form, html=f"<span>{form}</span>") if form and form not in ("–", "-", "—") else None

        col = {h: i for i, h in enumerate(header)}
        dynamic.comparative_forms = ComparativeForms(
            positiv=_cf(data[col["Positiv"]]) if "Positiv" in col and len(data) > col["Positiv"] else None,
            komparativ=_cf(data[col["Komparativ"]]) if "Komparativ" in col and len(data) > col["Komparativ"] else None,
            superlativ=_cf(data[col["Superlativ"]]) if "Superlativ" in col and len(data) > col["Superlativ"] else None,
        )


def _enrich_preposition(dynamic: WordDynamic, section: Tag) -> None:
    text = section.get_text()
    cases = [c for c in ("Dativ", "Akkusativ", "Genitiv") if c in text]
    if cases:
        dynamic.governed_case = cases
        dynamic.is_wechselpraposition = len(cases) >= 2


def _enrich_pronomen(dynamic: WordDynamic, section: Tag) -> None:
    h3 = section.find("div", class_="mw-heading3")
    if h3:
        heading = re.sub(r"\[.*?\]", "", h3.get_text(separator=" ", strip=True))
        dynamic.pronoun_type = re.sub(r"\s+", " ", heading).strip()

    table = section.find("table", class_="wikitable")
    if not table:
        return

    rows = table.find_all("tr")
    if not rows:
        return

    # Detect which column holds Singular forms
    header = [c.get_text(strip=True) for c in rows[0].find_all(["td", "th"])]
    singular_col = header.index("Singular") if "Singular" in header else 1

    pronoun_flexion: dict[str, FlexionCaseForm] = {}
    for row in rows[1:]:
        cells = row.find_all(["td", "th"])
        texts = [c.get_text(separator=" ", strip=True) for c in cells]
        if len(texts) <= singular_col:
            continue

        case_key = next((c for c in _NOUN_CASES if texts[0].startswith(c)), None)
        if not case_key:
            continue

        form = texts[singular_col]
        if form and form not in ("–", "-", "—"):
            pronoun_flexion[case_key] = FlexionCaseForm(
                article=None, form=form, html=f"<span>{form}</span>"
            )

    if pronoun_flexion:
        dynamic.pronoun_flexion = pronoun_flexion
