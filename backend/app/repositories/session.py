from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import update
from app.models.database import ConversationSession
from app.repositories.base import BaseRepository
from datetime import datetime, timezone

class SessionRepository(BaseRepository[ConversationSession]):
    """
    Repository for ConversationSession entity operations.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(ConversationSession, db_session)

    async def create_session(self, user_id: UUID | None = None, title: str | None = None) -> ConversationSession:
        return await self.create({
            "user_id": user_id,
            "title": title
        })

    async def get_user_sessions(self, user_id: UUID, limit: int = 20) -> list[ConversationSession]:
        query = (
            select(ConversationSession)
            .where(ConversationSession.user_id == user_id)
            .order_by(ConversationSession.last_activity_at.desc())
            .limit(limit)
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_session_with_messages(self, session_id: UUID) -> ConversationSession | None:
        query = (
            select(ConversationSession)
            .where(ConversationSession.id == session_id)
            .options(selectinload(ConversationSession.messages))
        )
        result = await self.db.execute(query)
        return result.scalars().first()

    async def update_session_activity(self, session_id: UUID, intent: str | None = None) -> None:
        stmt = (
            update(ConversationSession)
            .where(ConversationSession.id == session_id)
            .values(last_activity_at=datetime.now(timezone.utc))
        )
        if intent:
            stmt = stmt.values(last_intent=intent)
        await self.db.execute(stmt)
