import logging

import pymorphy3

from .base import AbstractMorphologyAnalyzer
from .schemas import MorphologyResult

logger = logging.getLogger(__name__)

# OpenCorpora POS → Universal POS
PYMORPHY_TO_UPOS: dict[str, str] = {
    "NOUN": "NOUN",
    "ADJF": "ADJ",   # full adjective
    "ADJS": "ADJ",   # short adjective
    "COMP": "ADJ",   # comparative
    "VERB": "VERB",
    "INFN": "VERB",  # infinitive
    "PRTF": "ADJ",   # full participle
    "PRTS": "ADJ",   # short participle
    "GRND": "ADV",   # gerund / verbal adverb
    "NUMR": "NUM",
    "ADVB": "ADV",
    "NPRO": "PRON",  # pronoun-noun (он, она, они)
    "PRED": "ADV",   # predicative (надо, можно)
    "PREP": "ADP",
    "CONJ": "CCONJ",
    "PRCL": "PART",
    "INTJ": "INTJ",
}


class RussianAnalyzer(AbstractMorphologyAnalyzer):
    language = "ru"

    def __init__(self, **_) -> None:
        logger.info("Loading pymorphy3 MorphAnalyzer...")
        self._morph = pymorphy3.MorphAnalyzer()
        logger.info("RussianAnalyzer ready.")

    def analyze(self, run_id: str, word: str, frequency: int) -> MorphologyResult:
        base = dict(run_id=run_id, original_word=word, language="ru", frequency=frequency)

        parses = self._morph.parse(word)
        if not parses:
            return MorphologyResult(**base, error="no_analysis")

        best = parses[0]
        pos_tag = best.tag.POS
        upos = PYMORPHY_TO_UPOS.get(pos_tag or "")

        if not upos:
            return MorphologyResult(**base, error="no_analysis")

        return MorphologyResult(
            **base,
            lemma=best.normal_form,
            part_of_speech=upos,
            forms=[],
        )
