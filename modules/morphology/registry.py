import logging
from .base import AbstractMorphologyAnalyzer

logger = logging.getLogger(__name__)

_registry: dict[str, AbstractMorphologyAnalyzer] = {}


def _load() -> None:
    from config import settings

    try:
        from .de import GermanAnalyzer
        _registry["de"] = GermanAnalyzer(index_path=settings.de_lookup_index)
    except ImportError as e:
        logger.warning("GermanAnalyzer unavailable (missing dependency: %s) — morphology jobs will fail.", e)

    try:
        from .ru import RussianAnalyzer
        _registry["ru"] = RussianAnalyzer()
    except ImportError as e:
        logger.warning("RussianAnalyzer unavailable (missing dependency: %s) — ru morphology jobs will fail.", e)


def init() -> None:
    """Load all analyzers. Call once at startup."""
    _load()
    if _registry:
        logger.info("Morphology registry loaded: %s", list(_registry.keys()))
    else:
        logger.warning("Morphology registry is empty — no analyzers loaded.")


def get(language: str) -> AbstractMorphologyAnalyzer | None:
    return _registry.get(language)
