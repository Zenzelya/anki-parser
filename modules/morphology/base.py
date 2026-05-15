from abc import ABC, abstractmethod
from .schemas import MorphologyResult


class AbstractMorphologyAnalyzer(ABC):
    @property
    @abstractmethod
    def language(self) -> str:
        ...

    @abstractmethod
    def analyze(self, run_id: str, word: str, frequency: int) -> MorphologyResult:
        """
        Analyze a word form: return its lemma, POS, and grammatical features.
        Returns MorphologyResult with error set if analysis fails.
        """
        ...
