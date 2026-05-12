"""REST endpoints for live play (create room from editor)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps.auth import CurrentUser
from app.mongo_store import get_structure
from app.play.engine import snapshot_quiz_for_room
from app.play.manager import PlayManager
from app.play.schemas_http import CreatePlayRoomBody, CreatePlayRoomResponse
from app.services import quiz_service

router = APIRouter(prefix="/play", tags=["play"])


@router.post("/rooms", response_model=CreatePlayRoomResponse)
async def create_play_room(
    data: CreatePlayRoomBody,
    user: CurrentUser,
    db: Session = Depends(get_db),
) -> CreatePlayRoomResponse:
    quiz = quiz_service.get_owned_quiz(db, data.quiz_id, user.id)
    if quiz is None:
        raise HTTPException(status_code=404, detail="Quiz not found")
    structure = get_structure(quiz.id)
    title, qtype, questions = snapshot_quiz_for_room(quiz, structure)
    try:
        mgr = PlayManager.get()
        room = await mgr.create_room(
            owner_user_id=user.id,
            quiz_id=quiz.id,
            quiz_title=title,
            quiz_type=qtype,
            questions=questions,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return CreatePlayRoomResponse(
        code=room.code,
        room_id=room.room_id,
        quiz_title=room.quiz_title,
        quiz_type=room.quiz_type,
        question_count=len(room.questions),
    )
