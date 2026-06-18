from uuid import UUID
from app.repositories.session import SessionRepository
from app.models.database import ConversationSession

class SessionService:
    def __init__(self, session_repo: SessionRepository):
        self.session_repo = session_repo

    async def create_session(self, user_id: UUID | None = None, title: str | None = None) -> ConversationSession:
        session = await self.session_repo.create_session(user_id=user_id, title=title)
        await self.session_repo.db.commit()
        await self.session_repo.db.refresh(session)
        return session

    async def get_user_sessions(self, user_id: UUID, limit: int = 20) -> list[ConversationSession]:
        return await self.session_repo.get_user_sessions(user_id, limit)

    async def get_session_history(self, session_id: UUID) -> ConversationSession | None:
        return await self.session_repo.get_session_with_messages(session_id)

    async def touch_session(self, session_id: UUID, intent: str | None = None) -> None:
        await self.session_repo.update_session_activity(session_id, intent)
        await self.session_repo.db.commit()
