"""
Language parser registry.

Each entry maps an ISO language code to the module that handles
pages on that language's Wiktionary site (XX.wiktionary.org).

Add a new language by:
  1. Creating modules/wiktionary/languages/XX.py with a parse() function
  2. Adding "XX": "modules.wiktionary.languages.XX" to _REGISTRY
"""
from __future__ import annotations

import importlib
from types import ModuleType

from modules.wiktionary.languages.base import ParseError

_REGISTRY: dict[str, str] = {
    "de": "modules.wiktionary.languages.de",
    "en": "modules.wiktionary.languages.en",
}


def get_language_parser(lang_code: str) -> ModuleType:
    """Return the language module for lang_code. Raises ParseError if not registered."""
    module_path = _REGISTRY.get(lang_code)
    if not module_path:
        raise ParseError(f"No parser registered for language: {lang_code!r}")
    return importlib.import_module(module_path)
