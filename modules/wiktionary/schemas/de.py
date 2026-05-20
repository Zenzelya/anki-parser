"""German-specific Pydantic schemas."""
from __future__ import annotations
from pydantic import BaseModel, Field

from modules.wiktionary.schemas.base import WordDynamicBase


# ── Noun flexion ───────────────────────────────────────────────────────────────

class FlexionCaseForm(BaseModel):
    article: str | None = None
    form: str
    html: str


class FlexionCase(BaseModel):
    singular: FlexionCaseForm | None = None
    plural: FlexionCaseForm | None = None
    singular_not_applicable: bool = False  # Pluraletantum (нет ед. числа)
    plural_not_applicable: bool = False     # Singularetantum (нет мн. числа)


class FlexionNoun(BaseModel):
    Nominativ: FlexionCase | None = None
    Genitiv: FlexionCase | None = None
    Dativ: FlexionCase | None = None
    Akkusativ: FlexionCase | None = None


# ── Verb flexion ───────────────────────────────────────────────────────────────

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


# ── Adjective / Adverb ────────────────────────────────────────────────────────

class ComparativeForm(BaseModel):
    form: str
    html: str


class ComparativeForms(BaseModel):
    positiv: ComparativeForm | None = None
    komparativ: ComparativeForm | None = None
    superlativ: ComparativeForm | None = None


# ── Verb moods ────────────────────────────────────────────────────────────────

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


# ── DeWordDynamic ─────────────────────────────────────────────────────────────

class DeWordDynamic(WordDynamicBase):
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
    is_wechselpräposition: bool | None = None

    # pronoun
    pronoun_type: str | None = None
    person: str | None = None
    number: str | None = None
    pronoun_flexion: dict[str, FlexionCaseForm] | None = None
