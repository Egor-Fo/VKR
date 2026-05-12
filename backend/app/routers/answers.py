from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps.auth import CurrentUser
from app.schemas.answer import AnswerCreate, AnswerRead, AnswerUpdate
from app.services import quiz_service

router = APIRouter(tags=["answers"])


@router.post("/quizzes/{quiz_id}/questions/{question_id}/answers", response_model=AnswerRead, status_code=status.HTTP_201_CREATED)
def add_answer(
    user: CurrentUser, quiz_id: int, question_id: str, data: AnswerCreate, db: Session = Depends(get_db)
) -> AnswerRead:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        answer = quiz_service.add_answer(db, quiz, question_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if answer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    return AnswerRead.model_validate(answer)


@router.patch("/quizzes/{quiz_id}/questions/{question_id}/answers/{answer_id}", response_model=AnswerRead)
def update_answer(
    user: CurrentUser,
    quiz_id: int,
    question_id: str,
    answer_id: str,
    data: AnswerUpdate,
    db: Session = Depends(get_db),
) -> AnswerRead:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        answer = quiz_service.update_answer(db, quiz, question_id, answer_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if answer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")
    return AnswerRead.model_validate(answer)


@router.delete("/quizzes/{quiz_id}/questions/{question_id}/answers/{answer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_answer(
    user: CurrentUser, quiz_id: int, question_id: str, answer_id: str, db: Session = Depends(get_db)
) -> None:
    quiz = quiz_service.get_owned_quiz(db, quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    try:
        deleted = quiz_service.delete_answer(db, quiz, question_id, answer_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")
