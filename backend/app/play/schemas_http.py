from pydantic import BaseModel, Field


class CreatePlayRoomBody(BaseModel):
    quiz_id: int = Field(ge=1)


class CreatePlayRoomResponse(BaseModel):
    code: str
    room_id: str
    quiz_title: str
    quiz_type: str
    question_count: int
