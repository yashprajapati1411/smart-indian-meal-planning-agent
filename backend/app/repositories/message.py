from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.database import ConversationMessage
from app.repositories.base import BaseRepository

class MessageRepository(BaseRepository[ConversationMessage]):
    """
    Repository for ConversationMessage entity operations.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(ConversationMessage, db_session)

    async def add_message(
        self, 
        session_id: UUID, 
        role: str, 
        content: str, 
        intent_snapshot: str | None = None, 
        parsed_entities: dict | None = None
    ) -> ConversationMessage:
        return await self.create({
            "session_id": session_id,
            "role": role,
            "content": content,
            "intent_snapshot": intent_snapshot,
            "parsed_entities": parsed_entities
        })

    async def get_recent_messages(self, session_id: UUID, limit: int = 10) -> list[ConversationMessage]:
        query = (
            select(ConversationMessage)
            .where(ConversationMessage.session_id == session_id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(limit)
        )
        result = await self.db.execute(query)
        # Return in chronological order
        return list(reversed(result.scalars().all()))
