from datetime import datetime

from pydantic import BaseModel, Field

from app.quiz_catalog import DEFAULT_QUIZ_TYPE
from app.schemas.question import QuestionRead


class QuizCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    quiz_type: str = Field(default=DEFAULT_QUIZ_TYPE, min_length=1, max_length=32)


class QuizUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    quiz_type: str | None = Field(default=None, min_length=1, max_length=32)


class QuizListItem(BaseModel):
    id: int
    title: str
    quiz_type: str
    updated_at: datetime
    question_count: int


class QuizStructure(BaseModel):
    questions: list[QuestionRead] = Field(default_factory=list)


class QuizFull(BaseModel):
    id: int
    title: str
    quiz_type: str
    structure: QuizStructure


class QuizStructureUpdate(BaseModel):
    structure: QuizStructure


class AIQuestionGenerateResponse(BaseModel):
    questions_added: int
