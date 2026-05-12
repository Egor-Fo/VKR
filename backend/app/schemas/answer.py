from pydantic import BaseModel, Field


class AnswerCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    is_correct: bool = False
    points: int | None = Field(default=None, ge=0, le=1_000_000)


class AnswerUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=2000)
    is_correct: bool | None = None
    points: int | None = Field(default=None, ge=0, le=1_000_000)


class AnswerRead(BaseModel):
    id: str
    text: str
    is_correct: bool
    points: int | None = None
