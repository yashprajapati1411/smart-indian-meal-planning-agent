from __future__ import annotations
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.ingredient import IngredientRepository
from app.services.types import NormalizedIngredient

class IngredientParserService:
    """
    Parses and normalizes raw ingredient input (free text) and merges it with
    pre-selected ingredient UUIDs, resolving aliases and checking names in the DB.
    """

    def __init__(self, ingredient_repo: IngredientRepository):
        self.ingredient_repo = ingredient_repo

    def _tokenize(self, raw_text: str) -> list[str]:
        """
        Splits raw_text by comma, semicolon, or newline.
        Strips leading/trailing whitespace per token.
        Converts to lowercase.
        Filters out blank tokens and tokens shorter than 2 characters.
        """
        if not raw_text:
            return []
        normalized_text = raw_text.replace(";", ",").replace("\n", ",")
        tokens = normalized_text.split(",")
        clean_tokens = []
        for token in tokens:
            cleaned = token.strip().lower()
            if len(cleaned) >= 2:
                clean_tokens.append(cleaned)
        return clean_tokens

    async def _resolve_token(self, token: str) -> NormalizedIngredient:
        """
        Attempts to resolve a single token to a DB Ingredient.
        Resolution order:
          1. search_by_name(token, limit=1) - exact-first ILIKE match.
          2. If no result: search_by_alias(token, limit=1).
          3. If still no result: return NormalizedIngredient with id=None, name=token.
        """
        # 1. Search by name
        results = await self.ingredient_repo.search_by_name(token, limit=1)
        if results:
            ing = results[0]
            return NormalizedIngredient(
                name=ing.name,
                raw_input=token,
                id=ing.id,
                slug=ing.slug
            )

        # 2. Search by alias
        results = await self.ingredient_repo.search_by_alias(token, limit=1)
        if results:
            ing = results[0]
            return NormalizedIngredient(
                name=ing.name,
                raw_input=token,
                id=ing.id,
                slug=ing.slug
            )

        # 3. Unresolved fallback (keep it)
        return NormalizedIngredient(
            name=token,
            raw_input=token,
            id=None,
            slug=None
        )

    async def resolve_ids(self, selected_ids: list[UUID]) -> list[NormalizedIngredient]:
        """
        Fetches Ingredient rows for each UUID in selected_ids.
        Skips IDs that do not exist.
        """
        normalized = []
        for ing_id in selected_ids:
            ing = await self.ingredient_repo.get(ing_id)
            if ing:
                normalized.append(
                    NormalizedIngredient(
                        name=ing.name,
                        raw_input=ing.name,
                        id=ing.id,
                        slug=ing.slug
                    )
                )
        return normalized

    async def parse(
        self,
        raw_text: str | None,
        selected_ids: list[UUID],
        db: AsyncSession | None = None,
    ) -> list[NormalizedIngredient]:
        """
        Main entry point. Orchestrates tokenization, resolution, and deduplication.
        """
        token_resolved = []
        if raw_text:
            tokens = self._tokenize(raw_text)
            for token in tokens:
                resolved = await self._resolve_token(token)
                token_resolved.append(resolved)

        id_resolved = []
        if selected_ids:
            id_resolved = await self.resolve_ids(selected_ids)

        merged_list = token_resolved + id_resolved

        seen_ids = set()
        seen_names = set()
        deduplicated = []

        # Process resolved ingredients first
        for ing in merged_list:
            if ing.id is not None:
                if ing.id not in seen_ids:
                    seen_ids.add(ing.id)
                    seen_names.add(ing.name.lower())
                    deduplicated.append(ing)

        # Process unresolved ingredients
        for ing in merged_list:
            if ing.id is None:
                name_lower = ing.name.lower()
                if name_lower not in seen_names:
                    seen_names.add(name_lower)
                    deduplicated.append(ing)

        return deduplicated
