from pydantic import BaseModel, Field, field_validator


class Mistake(BaseModel):
    quote: str = Field(min_length=1)
    correction: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    pattern: str | None = None
    practice: str | None = None


class VocabularyCardCandidate(BaseModel):
    term: str = Field(min_length=1)
    translation_ru: str = Field(min_length=1)
    definition_en: str | None = None
    example_sentence: str | None = None
    source_phrase: str | None = None
    level: str | None = None


class LessonAnalysisResult(BaseModel):
    title: str = ""
    summary: str
    strengths: list[str] = Field(default_factory=list)
    mistakes: list[Mistake] = Field(default_factory=list)
    vocabulary_cards: list[VocabularyCardCandidate] = Field(default_factory=list)
    homework: list[str] = Field(default_factory=list)

    @field_validator("vocabulary_cards")
    @classmethod
    def unique_vocabulary_cards(cls, cards: list[VocabularyCardCandidate]) -> list[VocabularyCardCandidate]:
        unique = {}
        for card in cards:
            term = " ".join(card.term.split())
            translation = " ".join(card.translation_ru.split())
            if not term or not translation:
                continue
            key = (term.casefold(), translation.casefold())
            unique.setdefault(key, card.model_copy(update={"term": term, "translation_ru": translation}))
        return list(unique.values())

