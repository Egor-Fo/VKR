from fastapi import Depends, FastAPI, Header, HTTPException, status

from app.config import Settings, get_settings
from app.generator import generate_quiz_questions
from app.schemas import GenerateQuizQuestionsRequest, GenerateQuizQuestionsResponse


def verify_service_key(
    settings: Settings = Depends(get_settings),
    x_service_key: str | None = Header(default=None, alias="X-Service-Key"),
) -> None:
    expected = settings.service_api_key
    if expected:
        if x_service_key != expected:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid service key")


app = FastAPI(title="Quiz AI Service", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "quiz-ai"}


@app.post("/v1/generate-quiz-questions", response_model=GenerateQuizQuestionsResponse)
def generate_questions(
    body: GenerateQuizQuestionsRequest,
    _: None = Depends(verify_service_key),
    settings: Settings = Depends(get_settings),
) -> GenerateQuizQuestionsResponse:
    try:
        raw_list = generate_quiz_questions(
            settings,
            body.prompt.strip(),
            body.context_text,
            body.quiz_mode,
            target_question_count=body.target_question_count,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"OpenAI request failed: {e}",
        ) from e

    if not raw_list:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Model returned no valid questions")

    return GenerateQuizQuestionsResponse(questions=raw_list)
