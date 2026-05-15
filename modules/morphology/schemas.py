from pydantic import BaseModel


class MorphologyJobPayload(BaseModel):
    run_id: str
    word: str
    language: str
    frequency: int


class WordFormResult(BaseModel):
    spelling: str
    grammatical_features: dict


class MorphologyResult(BaseModel):
    run_id: str
    original_word: str
    language: str
    frequency: int
    lemma: str | None = None
    part_of_speech: str | None = None
    forms: list[WordFormResult] | None = None
    error: str | None = None
