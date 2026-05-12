import json
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps.auth import CurrentUser
from app.mongo_store import get_question_counts, get_structure as mongo_get_structure
from app.schemas.quiz import (
    AIQuestionGenerateResponse,
    QuizCreate,
    QuizFull,
    QuizListItem,
    QuizStructure,
    QuizStructureUpdate,
    QuizUpdate,
)
from app.services import quiz_service
from app.services.ai_generation_context import build_ai_generation_context
from app.services.ai_question_count import resolve_target_question_count
from app.services.document_text import extract_text_from_upload

log = logging.getLogger(__name__)

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


@router.post("", response_model=QuizListItem, status_code=status.HTTP_201_CREATED)
def create_quiz(user: CurrentUser, data: QuizCreate, db: Session = Depends(get_db)):
    try:
        quiz = quiz_service.create_quiz(db, data, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return QuizListItem(
        id=quiz.id,
        title=quiz.title,
        quiz_type=quiz.quiz_type,
        updated_at=quiz.updated_at,
        question_count=0,
    )


@router.get("", response_model=list[QuizListItem])
def list_quizzes(user: CurrentUser, db: Session = Depends(get_db)):
    rows = quiz_service.list_quizzes(db, user.id)
    ids = [r.id for r in rows]
    counts = get_question_counts(ids)
    return [
        QuizListItem(
            id=r.id,
            title=r.title,
            quiz_type=r.quiz_type,
            updated_at=r.updated_at,
            question_count=counts.get(r.id, 0),
        )
        for r in rows
    ]


@router.get("/{quiz_id}", response_model=QuizFull)
def get_quiz(user: CurrentUser, quiz_id: int, db: Session = Depends(get_db)) -> QuizFull:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    return QuizFull(
        id=quiz.id,
        title=quiz.title,
        quiz_type=quiz.quiz_type,
        structure=QuizStructure.model_validate(mongo_get_structure(quiz.id)),
    )


@router.patch("/{quiz_id}", response_model=QuizListItem)
def update_quiz(user: CurrentUser, quiz_id: int, data: QuizUpdate, db: Session = Depends(get_db)):
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        updated = quiz_service.update_quiz(db, quiz, data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    counts = get_question_counts([updated.id])
    return QuizListItem(
        id=updated.id,
        title=updated.title,
        quiz_type=updated.quiz_type,
        updated_at=updated.updated_at,
        question_count=counts.get(updated.id, 0),
    )


@router.put("/{quiz_id}/structure", response_model=QuizFull)
def update_quiz_structure(
    user: CurrentUser, quiz_id: int, data: QuizStructureUpdate, db: Session = Depends(get_db)
) -> QuizFull:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        updated = quiz_service.replace_structure(db, quiz, data.structure.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return QuizFull(
        id=updated.id,
        title=updated.title,
        quiz_type=updated.quiz_type,
        structure=QuizStructure.model_validate(mongo_get_structure(updated.id)),
    )


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quiz(user: CurrentUser, quiz_id: int, db: Session = Depends(get_db)) -> None:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    quiz_service.delete_quiz(db, quiz)


@router.post("/{quiz_id}/ai-generate", response_model=AIQuestionGenerateResponse)
async def generate_ai_questions(
    user: CurrentUser,
    quiz_id: int,
    prompt: str = Form(...),
    source_url: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
) -> AIQuestionGenerateResponse:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")

    file_sections: list[tuple[str, str]] = []
    for file in files:
        if not file.filename:
            continue
        raw = await file.read()
        try:
            content = extract_text_from_upload(file.filename, raw)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        file_sections.append((file.filename, content))

    settings = get_settings()
    context_text, provenance = build_ai_generation_context(
        prompt=prompt.strip(),
        file_sections=file_sections,
        settings=settings,
        source_url=source_url.strip() or None,
    )
    if not (context_text or "").strip():
        url_err = provenance.get("url_error")
        if file_sections:
            detail = "Не удалось сформировать контекст из загруженных файлов (возможно, пустой текст)."
        elif provenance.get("source_url_requested") and url_err:
            detail = f"Не удалось загрузить страницу по ссылке: {url_err}"
        elif not settings.wiki_context_enabled and not provenance.get("source_url_requested"):
            detail = (
                "Загрузите файлы с текстом, укажите ссылку на страницу (source_url) "
                "или включите WIKI_CONTEXT_ENABLED для контекста из Википедии."
            )
        else:
            detail = (
                "Контекст пуст: уточните тему для Википедии, прикрепите документы "
                "или укажите рабочую http(s)-ссылку с текстом."
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)

    target_n = resolve_target_question_count(prompt.strip())
    log.info(
        "ai_generate context built quiz_id=%s user_id=%s target_questions=%s provenance=%s",
        quiz_id,
        user.id,
        target_n,
        json.dumps(provenance, ensure_ascii=False),
    )

    try:
        added = quiz_service.generate_questions_with_ai(
            db,
            quiz,
            prompt.strip(),
            context_text,
            target_question_count=target_n,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI generation failed: {exc}") from exc

    log.info(
        "ai_generate completed quiz_id=%s user_id=%s questions_added=%s user_files_mode=%s wiki_non_empty=%s url_fetched=%s",
        quiz_id,
        user.id,
        added,
        provenance.get("user_files_mode"),
        provenance.get("wiki_non_empty"),
        provenance.get("url_fetched"),
    )

    return AIQuestionGenerateResponse(questions_added=added)
