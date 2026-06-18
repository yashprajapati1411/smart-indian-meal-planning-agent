from typing import Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.database import Preference
from app.repositories.base import BaseRepository


class PreferenceRepository(BaseRepository[Preference]):
    """
    Repository for Preference entity operations.
    Manages the 1:1 preferences row linked to a user.
    All session commits are the caller's responsibility.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(Preference, db_session)

    async def get_user_preferences(self, user_id: UUID) -> Preference | None:
        """
        Retrieves the 1:1 preference row for a given user_id.
        Returns None if the user has not configured preferences yet.

        Query: SELECT * FROM preferences WHERE user_id = :user_id LIMIT 1
        """
        result = await self.db.execute(
            select(Preference).where(Preference.user_id == user_id)
        )
        return result.scalars().first()

    async def update_preferences(
        self, user_id: UUID, data: dict[str, Any]
    ) -> Preference:
        """
        Upserts (create-or-update) the preference row for a user.

        - If no row exists: inserts a new Preference with user_id + data.
        - If a row exists: applies the data dict fields to the existing row.

        Does NOT commit — caller is responsible for committing.
        Returns the final Preference ORM object.
        """
        db_preference = await self.get_user_preferences(user_id)
        if db_preference:
            return await self.update(db_preference, data)
        else:
            preference_data = {**data, "user_id": user_id}
            return await self.create(preference_data)
