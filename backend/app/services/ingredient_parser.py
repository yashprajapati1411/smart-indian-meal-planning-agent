import re
import logging
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.ingredient import IngredientRepository
from app.services.types import NormalizedIngredient

logger = logging.getLogger(__name__)

CANONICAL_INGREDIENTS = {
    "cottage cheese": "paneer",
    "indian cottage cheese": "paneer",
    "cilantro": "coriander",
    "yogurt": "curd",
    "bell pepper": "capsicum",
    "capsicums": "capsicum",
    "onions": "onion",
    "tomatoes": "tomato",
    "potatoes": "potato"
}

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
            # Remove punctuation
            cleaned = re.sub(r'[^\w\s]', '', cleaned)
            # Basic singularization for very common plural cases ending in 's'
            if cleaned.endswith('es') and len(cleaned) > 4:
                # 'tomatoes' -> 'tomato' (handled largely by canonical map, but as a fallback)
                pass
            elif cleaned.endswith('s') and not cleaned.endswith('ss') and len(cleaned) > 3:
                # Very basic plural removal if not in map
                if cleaned not in CANONICAL_INGREDIENTS:
                    cleaned = cleaned[:-1]

            if len(cleaned) >= 2:
                clean_tokens.append(cleaned)
        return clean_tokens

    async def _resolve_token(self, token: str) -> NormalizedIngredient:
        """
        Attempts to resolve a single token to a DB Ingredient.
        Resolution order:
          1. Exact match via get_exact_match(token)
          2. Canonical match (if token in CANONICAL_INGREDIENTS, try exact match again)
          3. Alias match via search_by_alias(token)
          4. ILIKE partial match via search_by_name(token)
        """
        logger.debug(f"Resolving token: '{token}'")

        # 1. Exact match
        exact_ing = await self.ingredient_repo.get_exact_match(token)
        if exact_ing:
            logger.debug(f"Token '{token}' resolved via EXACT MATCH to: {exact_ing.name}")
            return NormalizedIngredient(
                name=exact_ing.name,
                raw_input=token,
                id=exact_ing.id,
                slug=exact_ing.slug
            )

        # 2. Canonical Match
        if token in CANONICAL_INGREDIENTS:
            canonical_name = CANONICAL_INGREDIENTS[token]
            exact_ing = await self.ingredient_repo.get_exact_match(canonical_name)
            if exact_ing:
                logger.debug(f"Token '{token}' resolved via CANONICAL MATCH ({canonical_name}) to: {exact_ing.name}")
                return NormalizedIngredient(
                    name=exact_ing.name,
                    raw_input=token,
                    id=exact_ing.id,
                    slug=exact_ing.slug
                )

        # 3. Alias match
        alias_results = await self.ingredient_repo.search_by_alias(token, limit=1)
        if alias_results:
            ing = alias_results[0]
            logger.debug(f"Token '{token}' resolved via ALIAS MATCH to: {ing.name}")
            return NormalizedIngredient(
                name=ing.name,
                raw_input=token,
                id=ing.id,
                slug=ing.slug
            )

        # 4. ILIKE partial match
        name_results = await self.ingredient_repo.search_by_name(token, limit=1)
        if name_results:
            ing = name_results[0]
            logger.debug(f"Token '{token}' resolved via ILIKE MATCH to: {ing.name}")
            return NormalizedIngredient(
                name=ing.name,
                raw_input=token,
                id=ing.id,
                slug=ing.slug
            )

        # 5. Unresolved fallback
        logger.debug(f"Token '{token}' UNRESOLVED.")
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
