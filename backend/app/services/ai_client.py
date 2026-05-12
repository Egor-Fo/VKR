from typing import Any

import httpx

from app.config import get_settings


def call_ai_generate_questions(
    prompt: str,
    context_text: str,
    *,
    quiz_mode: str = "standard",
    target_question_count: int = 10,
) -> list[dict[str, Any]]:
    settings = get_settings()
    base = (settings.ai_service_url or "").strip().rstrip("/")
    if not base:
        raise ValueError("AI_SERVICE_URL is not configured")

    payload = {
        "prompt": prompt,
        "context_text": context_text,
        "quiz_mode": quiz_mode,
        "target_question_count": target_question_count,
    }
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if settings.ai_service_api_key:
        headers["X-Service-Key"] = settings.ai_service_api_key

    url = f"{base}/v1/generate-quiz-questions"
    with httpx.Client(timeout=120.0) as client:
        response = client.post(url, json=payload, headers=headers)

    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = response.json().get("detail", "")
        except Exception:
            detail = response.text[:500]
        raise ValueError(f"AI service error ({response.status_code}): {detail}") from e

    data = response.json()
    questions = data.get("questions")
    if not isinstance(questions, list):
        raise ValueError("AI service returned invalid payload (missing questions[])")
    return [q for q in questions if isinstance(q, dict)]
