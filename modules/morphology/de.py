import json
import logging
from pathlib import Path

import dwdsmor
import spacy

from .base import AbstractMorphologyAnalyzer
from .schemas import MorphologyResult, WordFormResult

logger = logging.getLogger(__name__)

# dwdsmor POS → Universal POS
DWDSMOR_TO_UPOS: dict[str, str] = {
    "V":      "VERB",
    "NN":     "NOUN",
    "NPROP":  "PROPN",
    "ADJ":    "ADJ",
    "ADV":    "ADV",
    "PROADV": "ADV",
    "PTCL":   "PART",
    "ART":    "DET",
    "DEM":    "DET",
    "PREP":   "ADP",
    "PREPART":"ADP",
    "POSTP":  "ADP",
    "CONJ":   "CCONJ",
    "INDEF":  "PRON",
    "POSS":   "PRON",
    "PPRO":   "PRON",
    "REL":    "PRON",
    "WPRO":   "PRON",
    "INTJ":   "INTJ",
    "CARD":   "NUM",
    "FRAC":   "NUM",
    "ORD":    "NUM",
}

_FEATURE_FIELDS = (
    "pos", "gender", "case", "number", "person",
    "tense", "mood", "nonfinite", "degree",
    "auxiliary", "inflection", "category",
)


class GermanAnalyzer(AbstractMorphologyAnalyzer):
    language = "de"

    def __init__(self, index_path: str = "") -> None:
        logger.info("Loading dwdsmor lemma automaton...")
        self._dwdsmor = dwdsmor.analyzer("lemma")

        try:
            logger.info("Loading spaCy de_zdl_lg model...")
            self._spacy = spacy.load("de_zdl_lg", disable=["parser", "ner", "senter"])
        except OSError:
            logger.warning("spaCy model de_zdl_lg not found — tier-3 fallback disabled.")
            self._spacy = None

        self._lookup: dict = {}
        if index_path and Path(index_path).is_file():
            logger.info("Loading context lookup index from %s...", index_path)
            with open(index_path, encoding="utf-8") as f:
                self._lookup = json.load(f)
            logger.info("Lookup index loaded: %d entries.", len(self._lookup))
        else:
            if index_path:
                logger.warning("Lookup index not found at %s — running without it.", index_path)
            else:
                logger.info("No lookup index configured — spaCy single-word fallback only.")

        logger.info("GermanAnalyzer ready.")

    def analyze(self, run_id: str, word: str, frequency: int) -> MorphologyResult:
        base = dict(run_id=run_id, original_word=word, language="de", frequency=frequency)

        # 1. dwdsmor — best morphological detail
        result = self._analyze_dwdsmor(word)
        if result:
            lemma, upos, features = result
            return MorphologyResult(
                **base,
                lemma=lemma,
                part_of_speech=upos,
                forms=[WordFormResult(spelling=word, grammatical_features=features)],
            )

        # 2. Lookup index — context-accurate POS from corpus sentences
        result = self._analyze_lookup(word)
        if result:
            lemma, upos, features = result
            return MorphologyResult(
                **base,
                lemma=lemma,
                part_of_speech=upos,
                forms=[WordFormResult(spelling=word, grammatical_features=features)],
            )

        # 3. spaCy single-word fallback — less accurate for ambiguous words
        if self._spacy is None:
            return MorphologyResult(**base, error="no_analysis")
        result = self._analyze_spacy(word)
        if result:
            lemma, upos, features = result
            return MorphologyResult(
                **base,
                lemma=lemma,
                part_of_speech=upos,
                forms=[WordFormResult(spelling=word, grammatical_features=features)],
            )

        return MorphologyResult(**base, error="no_analysis")

    # ------------------------------------------------------------------ #

    def _analyze_dwdsmor(self, word: str) -> tuple[str, str, dict] | None:
        try:
            traversals = list(self._dwdsmor.analyze(word, join_tags=True))
        except Exception as exc:
            logger.debug("dwdsmor exception for %r: %s", word, exc)
            return None

        for t in traversals:
            upos = DWDSMOR_TO_UPOS.get(t.pos or "")
            if not upos:
                continue
            features: dict = {"lang": "de", "source": "dwdsmor"}
            for field in _FEATURE_FIELDS:
                value = getattr(t, field, None)
                if value is not None:
                    features[field] = value
            return t.analysis, upos, features

        return None

    def _analyze_lookup(self, word: str) -> tuple[str, str, dict] | None:
        entry = self._lookup.get(word)
        if not entry:
            return None
        return entry["lemma"], entry["upos"], {**entry.get("features", {}), "source": "lookup"}

    def _analyze_spacy(self, word: str) -> tuple[str, str, dict] | None:
        try:
            doc = self._spacy(word)  # type: ignore[misc]
        except Exception as exc:
            logger.debug("spaCy exception for %r: %s", word, exc)
            return None

        if not doc:
            return None

        token = doc[0]
        upos = token.pos_

        accepted = {"NOUN", "PROPN", "VERB", "AUX", "ADJ", "ADV", "ADP",
                    "DET", "CCONJ", "SCONJ", "PRON", "INTJ", "NUM", "PART"}
        if upos not in accepted:
            return None

        lemma = token.lemma_
        if upos == "PROPN" and word and word[0].isupper() and lemma and lemma[0].islower():
            lemma = lemma.capitalize()

        features: dict = {"lang": "de", "source": "spacy", "tag": token.tag_}
        morph = token.morph.to_dict()
        if morph:
            features["morph"] = morph

        return lemma, upos, features
