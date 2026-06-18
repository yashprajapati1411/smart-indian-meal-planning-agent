from __future__ import annotations
import re
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.database import Ingredient

class IngredientNormalizer:
    """
    Standardizes ingredient names and resolves aliases using an in-memory cache
    of existing database ingredients.
    """

    def __init__(self, db_session: AsyncSession):
        self.db = db_session
        self.cache: dict[str, UUID] = {}  # Cleaned name or alias -> ID

    def clean_name(self, raw_name: str) -> str:
        """
        Converts name to lowercase, strips outer whitespace, and collapses
        consecutive internal spaces. Pluralization rules are not applied.
        """
        if not raw_name:
            return ""
        cleaned = str(raw_name).strip().lower()
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned

    async def initialize_cache(self) -> None:
        """
        Pre-loads all existing database ingredients (both by name and aliases)
        into the in-memory cache to prevent N+1 DB queries during import.
        """
        self.cache.clear()
        stmt = select(Ingredient)
        result = await self.db.execute(stmt)
        ingredients = result.scalars().all()

        for ing in ingredients:
            # Cache by canonical name
            cleaned_name = self.clean_name(ing.name)
            self.cache[cleaned_name] = ing.id

            # Cache by aliases
            if ing.aliases:
                for alias in ing.aliases:
                    if alias:
                        cleaned_alias = self.clean_name(alias)
                        self.cache[cleaned_alias] = ing.id

    def resolve_from_cache(self, cleaned_name: str) -> UUID | None:
        """
        Returns the cached UUID of the ingredient if it matches a name or alias.
        """
        return self.cache.get(cleaned_name)

    def add_to_cache(self, cleaned_name: str, ingredient_id: UUID) -> None:
        """
        Adds a new mapping to the local cache.
        """
        self.cache[cleaned_name] = ingredient_id
