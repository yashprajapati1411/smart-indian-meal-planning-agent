from uuid import UUID
from app.repositories.message import MessageRepository

class MemoryService:
    def __init__(self, message_repo: MessageRepository):
        self.message_repo = message_repo

    async def save_turn(
        self,
        session_id: UUID,
        user_message: str,
        assistant_message: str,
        intent: str,
        parsed_entities: dict | None = None
    ) -> None:
        # Save user message
        await self.message_repo.add_message(
            session_id=session_id,
            role="user",
            content=user_message,
            intent_snapshot=intent,
            parsed_entities=parsed_entities
        )
        
        # Save assistant message
        await self.message_repo.add_message(
            session_id=session_id,
            role="assistant",
            content=assistant_message,
            intent_snapshot=None,
            parsed_entities=None
        )
        await self.message_repo.db.commit()

    async def get_context(self, session_id: UUID) -> dict:
        """
        Retrieves the aggregated context by reading the recent history's parsed_entities.
        Implements context override logic: newer explicit entities overwrite older ones.
        """
        recent_messages = await self.message_repo.get_recent_messages(session_id, limit=10)
        
        aggregated_context = {}
        for msg in recent_messages:
            if msg.role == "user" and msg.parsed_entities:
                # Newer messages overwrite older ones in the same category
                for key, value in msg.parsed_entities.items():
                    # Check if the value is meaningful (e.g., non-empty list or string)
                    if value:
                        aggregated_context[key] = value
                    
        return aggregated_context
