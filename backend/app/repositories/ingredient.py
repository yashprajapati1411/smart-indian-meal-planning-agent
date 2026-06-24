from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.database import Ingredient
from app.repositories.base import BaseRepository


class IngredientRepository(BaseRepository[Ingredient]):
    """
    Repository for Ingredient entity operations.
    All session commits are the caller's responsibility.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(Ingredient, db_session)

    async def search_by_name(self, query: str, limit: int = 50) -> list[Ingredient]:
        """
        Case-insensitive partial match search on the `name` column.

        Query: SELECT * FROM ingredients WHERE name ILIKE '%query%' LIMIT :limit
        Returns an empty list if query is blank.
        """
        if not query or not query.strip():
            return []

        limit = min(limit, 100)

        stmt = (
            select(Ingredient)
            .where(Ingredient.name.ilike(f"%{query}%"))
            .order_by(Ingredient.name.asc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_exact_match(self, name: str) -> Ingredient | None:
        """
        Case-insensitive exact match on the `name` column.

        Query: SELECT * FROM ingredients WHERE lower(name) = lower(:name) LIMIT 1
        """
        if not name or not name.strip():
            return None

        stmt = (
            select(Ingredient)
            .where(Ingredient.name.ilike(name))
            .limit(1)
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def search_by_alias(self, alias: str, limit: int = 50) -> list[Ingredient]:
        """
        Searches the `aliases` ARRAY column using PostgreSQL's @> containment operator.

        Returns all ingredients whose aliases array contains the given alias token.
        Uses SQLAlchemy ARRAY .contains() which maps to: aliases @> ARRAY[:alias]

        Returns an empty list if alias is blank.
        NOTE: Falls back to a sequential scan in Phase 1 (no GIN index yet).
        GIN index optimisation is deferred to Phase 2.
        """
        if not alias or not alias.strip():
            return []

        limit = min(limit, 100)

        stmt = (
            select(Ingredient)
            .where(Ingredient.aliases.contains([alias]))
            .order_by(Ingredient.name.asc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_common_ingredients(self) -> list[Ingredient]:
        """
        Returns all ingredients where is_common = True.
        Ordered by name ASC for consistent UI display.

        Used to pre-populate the quick-select ingredient picker.
        """
        stmt = (
            select(Ingredient)
            .where(Ingredient.is_common.is_(True))
            .order_by(Ingredient.name.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_by_category(self, category: str) -> list[Ingredient]:
        """
        Returns all ingredients belonging to a specific category enum value.
        Ordered by name ASC.

        Valid categories: vegetables, spices, masalas, grains_flours, dairy,
                          lentils_legumes, oils_fats, herbs, nuts_seeds, protein, other
        """
        stmt = (
            select(Ingredient)
            .where(Ingredient.category == category)
            .order_by(Ingredient.name.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
