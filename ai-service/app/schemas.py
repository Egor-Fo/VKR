from typing import Any

from pydantic import BaseModel, Field


class GenerateQuizQuestionsRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=16000)
    context_text: str = Field(default="", max_length=500_000)
    """Режим квиза: standard (MCQ) или jeopardy (своя игра: раунд, тема, номинал)."""

    quiz_mode: str = Field(default="standard", min_length=1, max_length=32)
    target_question_count: int = Field(default=10, ge=1, le=50)


class GenerateQuizQuestionsResponse(BaseModel):
    questions: list[dict[str, Any]]
