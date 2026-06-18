from fastapi import APIRouter, Depends
from uuid import UUID
from app.api.deps import get_session_repository, get_message_repository
from app.repositories.session import SessionRepository
from app.repositories.message import MessageRepository
from app.schemas.common import SuccessResponse
from app.schemas.conversation import SessionResponse, MessageResponse

router = APIRouter(prefix="/sessions", tags=["Sessions"])

@router.post("", response_model=SuccessResponse[SessionResponse])
async def create_session(
    user_id: UUID | None = None,
    title: str | None = None,
    repo: SessionRepository = Depends(get_session_repository)
):
    session = await repo.create_session(user_id=user_id, title=title)
    await repo.db.commit()
    await repo.db.refresh(session)
    return SuccessResponse(data=SessionResponse.model_validate(session))

@router.get("/{user_id}", response_model=SuccessResponse[list[SessionResponse]])
async def get_user_sessions(
    user_id: UUID,
    repo: SessionRepository = Depends(get_session_repository)
):
    sessions = await repo.get_user_sessions(user_id=user_id)
    return SuccessResponse(data=[SessionResponse.model_validate(s) for s in sessions])

@router.get("/{session_id}/messages", response_model=SuccessResponse[list[MessageResponse]])
async def get_session_messages(
    session_id: UUID,
    repo: MessageRepository = Depends(get_message_repository)
):
    messages = await repo.get_recent_messages(session_id=session_id, limit=100)
    return SuccessResponse(data=[MessageResponse.model_validate(m) for m in messages])
