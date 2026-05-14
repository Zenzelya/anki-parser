from __future__ import annotations
from pydantic import BaseModel, Field


class ParseJobPayload(BaseModel):
    word_id: str
    lemma: str
    language: str
    translation_langs: list[str] = Field(default_factory=lambda: ["ru", "en", "de"])
    homonym_index: int = 0
    raw_html: str | None = None


# ── Flexion ────────────────────────────────────────────────────────────────────

class FlexionCaseForm(BaseModel):
    article: str | None = None
    form: str
    html: str


class FlexionCase(BaseModel):
    singular: FlexionCaseForm | None = None
    plural: FlexionCaseForm | None = None


class FlexionNoun(BaseModel):
    Nominativ: FlexionCase | None = None
    Genitiv: FlexionCase | None = None
    Dativ: FlexionCase | None = None
    Akkusativ: FlexionCase | None = None


class FlexionVerbEntry(BaseModel):
    pronoun: str | None = None
    full_form: str
    root: str | None = None
    termination: str | None = None
    tense: str
    root_changed: bool = False
    prefix: str | None = None
    infix: str | None = None
    auxiliary_verb: str | None = None
    is_principal_part: bool = False
    html: str


class ComparativeForm(BaseModel):
    form: str
    html: str


class ComparativeForms(BaseModel):
    positiv: ComparativeForm | None = None
    komparativ: ComparativeForm | None = None
    superlativ: ComparativeForm | None = None


class ImperativeEntry(BaseModel):
    form: str
    html: str


class ImperativeForms(BaseModel):
    du: ImperativeEntry | None = None
    ihr: ImperativeEntry | None = None
    wir: ImperativeEntry | None = None
    Sie: ImperativeEntry | None = None


class KonjunktivIIEntry(BaseModel):
    form: str
    html: str


class KonjunktivIIForms(BaseModel):
    ich: KonjunktivIIEntry | None = None
    du: KonjunktivIIEntry | None = None
    er_sie_es: KonjunktivIIEntry | None = Field(None, alias="er/sie/es")
    wir: KonjunktivIIEntry | None = None
    ihr: KonjunktivIIEntry | None = None
    sie_Sie: KonjunktivIIEntry | None = Field(None, alias="Sie/sie")

    model_config = {"populate_by_name": True}


# ── Translation ────────────────────────────────────────────────────────────────

class Translation(BaseModel):
    text: str
    link: str | None = None


# ── Example ───────────────────────────────────────────────────────────────────

class Example(BaseModel):
    de: str
    ru: str | None = None
    en: str | None = None


# ── Static / Dynamic ──────────────────────────────────────────────────────────

class WordStatic(BaseModel):
    lemma: str
    language: str
    part_of_speech: str


class WordDynamic(BaseModel):
    ipa: str | None = None
    audio_url: str | None = None
    examples: list[Example] = Field(default_factory=list)
    translations: dict[str, list[Translation]] = Field(default_factory=dict)
    url: str | None = None

    # verb
    verb_type: str | None = None
    regularity: str | None = None
    is_separable: bool | None = None
    prefix: str | None = None
    auxiliary_verb: str | None = None
    reflexive: bool | None = None
    reflexive_pronoun_case: str | None = None
    flexion: list[FlexionVerbEntry] | None = None
    imperative_forms: ImperativeForms | None = None
    konjunktiv_ii_forms: KonjunktivIIForms | None = None

    # noun
    gender: str | None = None
    declension_type: str | None = None
    genitiv_singular: str | None = None
    plural: str | None = None
    noun_flexion: FlexionNoun | None = None

    # adjective / adverb
    is_comparable: bool | None = None
    comparative_forms: ComparativeForms | None = None

    # preposition
    governed_case: list[str] | None = None
    is_wechselpraposition: bool | None = None

    # pronoun
    pronoun_type: str | None = None
    person: str | None = None
    number: str | None = None
    pronoun_flexion: dict[str, FlexionCaseForm] | None = None


# ── Job result ─────────────────────────────────────────────────────────────────

class ParseResult(BaseModel):
    word_id: str
    raw_html: str
    static: WordStatic
    dynamic: WordDynamic
    validation_errors: list[str] = Field(default_factory=list)
