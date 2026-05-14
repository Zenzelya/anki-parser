"""
Validates parsed Wiktionary data before sending to NestJS.
Returns a list of human-readable error strings.
Empty list = valid.
"""
from modules.wiktionary.schemas.base import WordStatic, WordDynamicBase
from modules.wiktionary.schemas.de import DeWordDynamic


def validate(static: WordStatic, dynamic: WordDynamicBase) -> list[str]:
    errors: list[str] = []

    errors.extend(_validate_static(static))
    errors.extend(_validate_dynamic(static.part_of_speech, dynamic))

    return errors


def _validate_static(static: WordStatic) -> list[str]:
    errors = []
    if not static.lemma:
        errors.append("static.lemma is empty")
    if not static.language:
        errors.append("static.language is empty")
    if static.part_of_speech == "no data":
        errors.append("part_of_speech could not be determined")
    return errors


def _validate_dynamic(pos: str, dynamic: WordDynamicBase) -> list[str]:
    errors = []

    if not dynamic.translations:
        errors.append("translations are empty")

    if not isinstance(dynamic, DeWordDynamic):
        return errors

    if pos == "Verb":
        errors.extend(_validate_verb(dynamic))
    elif pos == "Substantiv":
        errors.extend(_validate_noun(dynamic))
    elif pos == "Adjektiv":
        errors.extend(_validate_adjective(dynamic))
    elif pos == "Präposition":
        errors.extend(_validate_preposition(dynamic))

    return errors


def _validate_verb(dynamic: DeWordDynamic) -> list[str]:
    errors = []
    if not dynamic.auxiliary_verb:
        errors.append("verb: auxiliary_verb is missing")
    if not dynamic.flexion:
        errors.append("verb: flexion is empty")
    else:
        tenses = {e.tense for e in dynamic.flexion}
        if "Präsens" not in tenses:
            errors.append("verb: Präsens forms are missing")
        if "Partizip II" not in tenses:
            errors.append("verb: Partizip II form is missing")
    return errors


def _validate_noun(dynamic: DeWordDynamic) -> list[str]:
    errors = []
    if not dynamic.gender:
        errors.append("noun: gender is missing")
    if not dynamic.noun_flexion:
        errors.append("noun: flexion table is empty")
    return errors


def _validate_adjective(dynamic: DeWordDynamic) -> list[str]:
    errors = []
    if dynamic.is_comparable and not dynamic.comparative_forms:
        errors.append("adjective: is_comparable=true but comparative_forms is empty")
    return errors


def _validate_preposition(dynamic: DeWordDynamic) -> list[str]:
    errors = []
    if not dynamic.governed_case:
        errors.append("preposition: governed_case is missing")
    return errors
