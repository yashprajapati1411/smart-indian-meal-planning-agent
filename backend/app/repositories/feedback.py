from typing import Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.database import UserFeedback
from app.repositories.base import BaseRepository


class FeedbackRepository(BaseRepository[UserFeedback]):
    """
    Repository for UserFeedback entity operations.
    All session commits are the caller's responsibility.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(UserFeedback, db_session)

    async def create_feedback(self, feedback_data: dict[str, Any]) -> UserFeedback:
        """
        Inserts a new user_feedback row.

        Expected feedback_data keys:
            user_id       (UUID, required)
            recipe_id     (UUID, required)
            feedback_type (str, required) — one of: like, dislike, save, cooked, rated
            rating        (int | None, optional) — 1–5, only relevant for 'rated' type
            notes         (str | None, optional)

        Uniqueness on (user_id, recipe_id, feedback_type) is enforced at the
        database level via the uq_user_recipe_feedback constraint.
        Callers must catch sqlalchemy.exc.IntegrityError for duplicate submissions.

        Does NOT commit — caller is responsible for committing.
        """
        return await self.create(feedback_data)

    async def get_user_feedback(
        self,
        user_id: UUID,
        recipe_id: UUID | None = None,
        feedback_type: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[UserFeedback]:
        """
        Retrieves feedback rows for a specific user, with optional filters.

        Args:
            user_id         Required. Filters to this user's feedback only.
            recipe_id       Optional. Further filters to a specific recipe.
            feedback_type   Optional. Filters to a specific type enum value
                            (like, dislike, save, cooked, rated).
            skip            Offset for pagination (default 0).
            limit           Max rows to return (default 50).

        Returns rows ordered by created_at DESC.
        Returns an empty list if no rows match.
        """
        stmt = (
            select(UserFeedback)
            .where(UserFeedback.user_id == user_id)
        )

        if recipe_id is not None:
            stmt = stmt.where(UserFeedback.recipe_id == recipe_id)
        if feedback_type and feedback_type.strip():
            stmt = stmt.where(UserFeedback.feedback_type == feedback_type)

        limit = min(limit, 100)

        stmt = (
            stmt
            .order_by(UserFeedback.created_at.desc())
            .offset(skip)
            .limit(limit)
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())
