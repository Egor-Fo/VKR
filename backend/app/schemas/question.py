from pydantic import BaseModel, Field

from app.schemas.answer import AnswerRead


class QuestionCreate(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    type: str = Field(default="mcq", min_length=1, max_length=50)
    difficulty: str = Field(default="medium", min_length=1, max_length=50)
    """Номинал вопроса (только для типа jeopardy)."""

    points: int | None = Field(default=None, ge=1, le=1_000_000)
    """Раунд и тема — только для «Своя игра» (jeopardy)."""

    round_title: str | None = Field(default=None, max_length=200)
    category_title: str | None = Field(default=None, max_length=200)


class QuestionUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=5000)
    type: str | None = Field(default=None, min_length=1, max_length=50)
    difficulty: str | None = Field(default=None, min_length=1, max_length=50)
    points: int | None = Field(default=None, ge=1, le=1_000_000)
    round_title: str | None = Field(default=None, max_length=200)
    category_title: str | None = Field(default=None, max_length=200)


class QuestionRead(BaseModel):
    id: str
    text: str
    type: str
    difficulty: str
    points: int | None = None
    round_title: str | None = None
    category_title: str | None = None
    image_url: str | None = None
    answers: list[AnswerRead] = Field(default_factory=list)
