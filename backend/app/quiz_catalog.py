"""Quiz modes and allowed question kinds (labels for API / UI)."""

from __future__ import annotations

from pydantic import BaseModel, Field

QUIZ_TYPE_STANDARD = "standard"
QUIZ_TYPE_HUNDRED = "hundred_to_one"
QUIZ_TYPE_JEOPARDY = "jeopardy"

DEFAULT_QUIZ_TYPE = QUIZ_TYPE_STANDARD

ALLOWED_QUIZ_TYPES = frozenset({QUIZ_TYPE_STANDARD, QUIZ_TYPE_HUNDRED, QUIZ_TYPE_JEOPARDY})

QUESTION_TYPE_MCQ = "mcq"
QUESTION_TYPE_OPEN = "open_single"
QUESTION_TYPE_HUNDRED = "hundred_to_one"
QUESTION_TYPE_JEOPARDY = "jeopardy"

QUESTION_TYPES_BY_QUIZ: dict[str, tuple[str, ...]] = {
    QUIZ_TYPE_STANDARD: (QUESTION_TYPE_MCQ, QUESTION_TYPE_OPEN),
    QUIZ_TYPE_HUNDRED: (QUESTION_TYPE_HUNDRED,),
    QUIZ_TYPE_JEOPARDY: (QUESTION_TYPE_JEOPARDY,),
}

LABEL_QUIZ: dict[str, str] = {
    QUIZ_TYPE_STANDARD: "Стандарт",
    QUIZ_TYPE_HUNDRED: "100 к 1",
    QUIZ_TYPE_JEOPARDY: "Своя игра",
}

LABEL_QUESTION: dict[str, str] = {
    QUESTION_TYPE_MCQ: "Выбор варианта (MCQ)",
    QUESTION_TYPE_OPEN: "Открытый ответ (один верный текст)",
    QUESTION_TYPE_HUNDRED: "6 ответов со своей стоимостью",
    QUESTION_TYPE_JEOPARDY: "Своя игра: раунд, тема, номинал, один ответ",
}


def normalize_quiz_type(raw: str | None) -> str:
    t = (raw or DEFAULT_QUIZ_TYPE).strip()
    if t not in ALLOWED_QUIZ_TYPES:
        raise ValueError(f"Unknown quiz_type: {t!r}. Allowed: {', '.join(sorted(ALLOWED_QUIZ_TYPES))}")
    return t


def allowed_question_types(quiz_type: str) -> tuple[str, ...]:
    return QUESTION_TYPES_BY_QUIZ.get(quiz_type, QUESTION_TYPES_BY_QUIZ[DEFAULT_QUIZ_TYPE])


def assert_question_type_allowed(quiz_type: str, question_type: str) -> None:
    if question_type not in allowed_question_types(quiz_type):
        allowed = ", ".join(allowed_question_types(quiz_type))
        raise ValueError(f"Question type {question_type!r} is not allowed for this quiz mode. Use: {allowed}")


class QuestionTypeInfo(BaseModel):
    id: str
    label: str


class QuizTypeInfo(BaseModel):
    id: str
    label: str
    question_types: list[QuestionTypeInfo] = Field(default_factory=list)


def quiz_catalog_payload() -> dict[str, list[dict[str, object]]]:
    items: list[QuizTypeInfo] = []
    for qz in (QUIZ_TYPE_STANDARD, QUIZ_TYPE_HUNDRED, QUIZ_TYPE_JEOPARDY):
        qt_infos = [
            QuestionTypeInfo(id=qt, label=LABEL_QUESTION.get(qt, qt))
            for qt in QUESTION_TYPES_BY_QUIZ[qz]
        ]
        items.append(QuizTypeInfo(id=qz, label=LABEL_QUIZ.get(qz, qz), question_types=qt_infos))
    return {"quiz_types": [m.model_dump() for m in items]}
