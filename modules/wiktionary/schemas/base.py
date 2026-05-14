from __future__ import annotations
from pydantic import BaseModel, Field


class ParseJobPayload(BaseModel):
    word_id: str
    lemma: str
    language: str
    translation_langs: list[str] = Field(default_factory=lambda: ["ru", "en", "de"])
    homonym_index: int = 0
    raw_html: str | None = None


class Translation(BaseModel):
    text: str
    link: str | None = None


class Example(BaseModel):
    de: str | None = None
    ru: str | None = None
    en: str | None = None


class WordStatic(BaseModel):
    lemma: str
    language: str
    part_of_speech: str


class WordDynamicBase(BaseModel):
    """Fields shared across all languages."""
    ipa: str | None = None
    audio_url: str | None = None
    examples: list[Example] = Field(default_factory=list)
    translations: dict[str, list[Translation]] = Field(default_factory=dict)
    url: str | None = None


class ParseResult(BaseModel):
    word_id: str
    raw_html: str
    static: WordStatic
    dynamic: WordDynamicBase
    validation_errors: list[str] = Field(default_factory=list)
