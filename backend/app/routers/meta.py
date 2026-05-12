from fastapi import APIRouter

from app.quiz_catalog import quiz_catalog_payload

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/quiz-catalog")
def get_quiz_catalog() -> dict[str, list[dict[str, object]]]:
    return quiz_catalog_payload()
