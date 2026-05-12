from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps.auth import CurrentUser
from app.schemas.question import QuestionCreate, QuestionRead, QuestionUpdate
from app.services import quiz_service

router = APIRouter(tags=["questions"])


@router.post("/quizzes/{quiz_id}/questions", response_model=QuestionRead, status_code=status.HTTP_201_CREATED)
def add_question(user: CurrentUser, quiz_id: int, data: QuestionCreate, db: Session = Depends(get_db)) -> QuestionRead:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        question = quiz_service.add_question(db, quiz, data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return QuestionRead.model_validate(question)


@router.patch("/quizzes/{quiz_id}/questions/{question_id}", response_model=QuestionRead)
def update_question(
    user: CurrentUser, quiz_id: int, question_id: str, data: QuestionUpdate, db: Session = Depends(get_db)
) -> QuestionRead:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        question = quiz_service.update_question(db, quiz, question_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    return QuestionRead.model_validate(question)


@router.delete("/quizzes/{quiz_id}/questions/{question_id}/image", response_model=QuestionRead)
def delete_question_image(
    user: CurrentUser, quiz_id: int, question_id: str, db: Session = Depends(get_db)
) -> QuestionRead:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    question = quiz_service.clear_question_image(db, quiz, question_id)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    return QuestionRead.model_validate(question)


@router.post(
    "/quizzes/{quiz_id}/questions/{question_id}/image",
    response_model=QuestionRead,
)
async def upload_question_image(
    user: CurrentUser,
    quiz_id: int,
    question_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> QuestionRead:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        data = await file.read()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Не удалось прочитать файл") from exc
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Пустой файл")
    try:
        updated = quiz_service.set_question_image_bytes(db, quiz, question_id, data, file.content_type)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    return QuestionRead.model_validate(updated)


@router.delete("/quizzes/{quiz_id}/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(user: CurrentUser, quiz_id: int, question_id: str, db: Session = Depends(get_db)) -> None:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    deleted = quiz_service.delete_question(db, quiz, question_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
