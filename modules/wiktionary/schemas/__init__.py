"""
Public re-exports for modules.wiktionary.schemas.

Import from here to stay language-agnostic:
    from modules.wiktionary.schemas import ParseJobPayload, WordStatic, ...

For German-specific types import directly:
    from modules.wiktionary.schemas.de import DeWordDynamic, FlexionVerbEntry, ...
"""
from modules.wiktionary.schemas.base import (
    ParseJobPayload,
    Translation,
    Example,
    WordStatic,
    WordDynamicBase,
    ParseResult,
)
from modules.wiktionary.schemas.de import (
    FlexionCaseForm,
    FlexionCase,
    FlexionNoun,
    FlexionVerbEntry,
    ComparativeForm,
    ComparativeForms,
    ImperativeEntry,
    ImperativeForms,
    KonjunktivIIEntry,
    KonjunktivIIForms,
    DeWordDynamic,
)

# Backward-compatible alias — existing code using WordDynamic keeps working
WordDynamic = DeWordDynamic

__all__ = [
    # base
    "ParseJobPayload",
    "Translation",
    "Example",
    "WordStatic",
    "WordDynamicBase",
    "ParseResult",
    # de
    "FlexionCaseForm",
    "FlexionCase",
    "FlexionNoun",
    "FlexionVerbEntry",
    "ComparativeForm",
    "ComparativeForms",
    "ImperativeEntry",
    "ImperativeForms",
    "KonjunktivIIEntry",
    "KonjunktivIIForms",
    "DeWordDynamic",
    # alias
    "WordDynamic",
]
