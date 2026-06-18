from typing import Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.database import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """
    Repository for User entity operations.
    All session commits are the caller's responsibility.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(User, db_session)

    # ------------------------------------------------------------------
    # Existing method — kept as required
    # ------------------------------------------------------------------

    async def create_anonymous_user(self) -> User:
        """
        Creates an anonymous guest user row in PostgreSQL.
        Sets is_anonymous=True, is_active=True, display_name='Guest User'.
        Does NOT commit — caller is responsible for committing.
        """
        user_data = {
            "is_anonymous": True,
            "is_active": True,
            "display_name": "Guest User",
        }
        return await self.create(user_data)

    # ------------------------------------------------------------------
    # New methods
    # ------------------------------------------------------------------

    async def create_user(self, user_data: dict[str, Any]) -> User:
        """
        Creates a new user row (registered or anonymous).
        Delegates to BaseRepository.create().

        Expected user_data keys:
            email (str | None), password_hash (str | None),
            display_name (str | None), is_anonymous (bool), is_active (bool)

        Does NOT commit — caller is responsible for committing.
        """
        return await self.create(user_data)

    async def get_by_id(self, user_id: UUID) -> User | None:
        """
        Retrieves a user by primary key UUID.
        Returns None if not found.
        """
        return await self.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        """
        Retrieves a user by unique email address.
        Returns None if no user with that email exists.

        Query: SELECT * FROM users WHERE email = :email LIMIT 1
        """
        result = await self.db.execute(
            select(User).where(User.email == email)
        )
        return result.scalars().first()
