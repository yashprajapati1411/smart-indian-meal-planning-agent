from __future__ import annotations
import hashlib
import re
import uuid
import structlog
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import insert

from app.models.database import Recipe, Ingredient, RecipeIngredient, NutritionData
from app.ingestion.loaders.base import BaseLoader
from app.ingestion.parsers.base import BaseParser
from app.ingestion.normalizers.ingredient_normalizer import IngredientNormalizer
from app.ingestion.types import ParsedRecipe, ImportStats

logger = structlog.get_logger()

class RecipeImporter:
    """
    Coordinates dataset loading, parsing, normalization, and bulk importation
    into PostgreSQL with full transaction control.
    """

    def __init__(self, db_session: AsyncSession, normalizer: IngredientNormalizer, batch_size: int = 1000):
        self.db = db_session
        self.normalizer = normalizer
        self.batch_size = batch_size
        self.stats = ImportStats()

    def calculate_instructions_hash(self, instructions: str) -> str:
        """
        Generates a SHA-256 hash of stripped/cleaned instructions text.
        """
        if not instructions:
            return ""
        cleaned = str(instructions).strip()
        return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()

    async def check_duplicates(self, candidates: list[tuple[str, str]]) -> set[tuple[str, str]]:
        """
        Checks a list of (normalized_name, instructions_hash) against existing
        recipes in the database by querying matching names and hashing in-memory.
        """
        if not candidates:
            return set()

        names = {c[0] for c in candidates}
        stmt = select(Recipe).where(Recipe.name.in_(list(names)))
        result = await self.db.execute(stmt)
        db_recipes = result.scalars().all()

        existing_duplicates = set()
        for r in db_recipes:
            db_name_norm = r.name.strip().lower()
            db_hash = self.calculate_instructions_hash(r.instructions)
            existing_duplicates.add((db_name_norm, db_hash))

        duplicates_found = set()
        for name_norm, instr_hash in candidates:
            if (name_norm, instr_hash) in existing_duplicates:
                duplicates_found.add((name_norm, instr_hash))

        return duplicates_found

    def _slugify(self, text: str) -> str:
        cleaned = text.strip().lower()
        cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned)
        cleaned = re.sub(r"-+", "-", cleaned)
        cleaned = cleaned.strip("-")
        return cleaned if cleaned else "recipe"

    async def generate_unique_slug(self, name: str, existing_slugs: set[str]) -> str:
        """
        Generates a unique URL slug checking both database and active batch slugs.
        Raises ValueError if it cannot generate a unique slug after 1000 attempts.
        """
        base_slug = self._slugify(name)
        slug = base_slug
        counter = 2
        max_attempts = 1000

        while counter <= max_attempts:
            if slug not in existing_slugs:
                # Query DB to make sure slug isn't already taken
                stmt = select(Recipe.id).where(Recipe.slug == slug)
                result = await self.db.execute(stmt)
                if result.first() is None:
                    existing_slugs.add(slug)
                    return slug
            slug = f"{base_slug}-{counter}"
            counter += 1

        raise ValueError(f"Too many slug collisions for recipe name: {name}")

    async def import_batch(self, batch_recipes: list[ParsedRecipe]) -> None:
        """
        Imports a parsed batch of recipe records in a transaction-safe manner.
        """
        # Step 1: Detect and filter duplicates in the batch and against the DB
        candidates = []
        recipe_map = {}  # (normalized_name, hash) -> ParsedRecipe

        for pr in batch_recipes:
            name_norm = pr.name.strip().lower()
            instr_hash = self.calculate_instructions_hash(pr.instructions)
            key = (name_norm, instr_hash)
            if key in recipe_map:
                # In-batch duplicate
                self.stats.skipped_duplicates += 1
                continue
            recipe_map[key] = pr
            candidates.append(key)

        db_duplicates = await self.check_duplicates(candidates)

        filtered_recipes = []
        for key, pr in recipe_map.items():
            if key in db_duplicates:
                self.stats.skipped_duplicates += 1
            else:
                filtered_recipes.append(pr)

        if not filtered_recipes:
            return

        # Step 2: Collect all unresolved ingredient names in the batch
        unresolved_names = set()
        for pr in filtered_recipes:
            for ing in pr.ingredients:
                cleaned_name = self.normalizer.clean_name(ing.name)
                if cleaned_name and not self.normalizer.resolve_from_cache(cleaned_name):
                    unresolved_names.add(cleaned_name)

        # Step 3: Resolve unresolved ingredients against the DB, creating new ones
        if unresolved_names:
            # Query DB by exact name match
            stmt = select(Ingredient).where(Ingredient.name.in_(list(unresolved_names)))
            result = await self.db.execute(stmt)
            db_ingredients = result.scalars().all()

            resolved_map = {}
            for ing in db_ingredients:
                resolved_map[self.normalizer.clean_name(ing.name)] = ing.id
                if ing.aliases:
                    for alias in ing.aliases:
                        if alias:
                            resolved_map[self.normalizer.clean_name(alias)] = ing.id

            # For remaining unresolved, check aliases via contains query
            still_unresolved = unresolved_names - set(resolved_map.keys())
            for name in list(still_unresolved):
                stmt = select(Ingredient).where(Ingredient.aliases.contains([name]))
                res = await self.db.execute(stmt)
                ing = res.scalars().first()
                if ing:
                    resolved_map[name] = ing.id
                    still_unresolved.remove(name)

            # Insert truly unknown ingredients
            new_ingredients = []
            active_slugs = set()
            for name in still_unresolved:
                slug = self._slugify(name)
                # Ensure unique slug for ingredient
                counter = 2
                ing_slug = slug
                max_attempts = 1000
                while counter <= max_attempts:
                    if ing_slug not in active_slugs:
                        stmt = select(Ingredient.id).where(Ingredient.slug == ing_slug)
                        res = await self.db.execute(stmt)
                        if res.first() is None:
                            active_slugs.add(ing_slug)
                            break
                    ing_slug = f"{slug}-{counter}"
                    counter += 1
                else:
                    raise ValueError(f"Too many slug collisions for ingredient name: {name}")

                new_ing = Ingredient(
                    id=uuid.uuid4(),
                    name=name.title(),
                    slug=ing_slug,
                    aliases=[],
                    category="other",
                    is_common=False
                )
                self.db.add(new_ing)
                new_ingredients.append((name, new_ing))

            if new_ingredients or resolved_map:
                await self.db.flush()
                # Update cache with new elements
                for name, ing in new_ingredients:
                    self.normalizer.add_to_cache(name, ing.id)
                for name, ing_id in resolved_map.items():
                    self.normalizer.add_to_cache(name, ing_id)

        # Step 4: Bulk insert Recipes, Nutrition, and links
        recipe_inserts = []
        nutrition_inserts = []
        link_inserts = []
        existing_slugs = set()

        for pr in filtered_recipes:
            recipe_id = uuid.uuid4()
            slug = await self.generate_unique_slug(pr.name, existing_slugs)

            recipe_inserts.append({
                "id": recipe_id,
                "name": pr.name,
                "slug": slug,
                "cuisine": pr.cuisine,
                "meal_type": pr.meal_type,
                "cooking_time_min": pr.cooking_time_min,
                "instructions": pr.instructions,
                "servings": pr.servings,
                "ingredient_count": len(pr.ingredients),
                "source_url": pr.source_url,
                "image_url": pr.image_url,
                "diet_type": pr.diet_type,
                "is_published": pr.is_published,
            })

            # Prepare nutrition data if any fields exist
            nutrition_fields = [
                pr.calories_kcal, pr.protein_g, pr.carbohydrates_g,
                pr.fat_g, pr.fiber_g, pr.sodium_mg, pr.sugar_g
            ]
            if any(x is not None for x in nutrition_fields):
                nutrition_inserts.append({
                    "id": uuid.uuid4(),
                    "recipe_id": recipe_id,
                    "serving_size": "1 serving",
                    "calories_kcal": pr.calories_kcal,
                    "protein_g": pr.protein_g,
                    "carbohydrates_g": pr.carbohydrates_g,
                    "fat_g": pr.fat_g,
                    "fiber_g": pr.fiber_g,
                    "sodium_mg": pr.sodium_mg,
                    "sugar_g": pr.sugar_g,
                    "data_source": "estimated",
                })

            # Prepare recipe ingredient links
            for ing in pr.ingredients:
                cleaned_name = self.normalizer.clean_name(ing.name)
                ing_id = self.normalizer.resolve_from_cache(cleaned_name)
                if ing_id:
                    link_inserts.append({
                        "id": uuid.uuid4(),
                        "recipe_id": recipe_id,
                        "ingredient_id": ing_id,
                        "quantity": ing.quantity,
                        "unit": ing.unit,
                        "preparation": ing.preparation,
                        "is_optional": ing.is_optional,
                        "sort_order": ing.sort_order
                    })

        if recipe_inserts:
            await self.db.execute(insert(Recipe), recipe_inserts)
        if nutrition_inserts:
            await self.db.execute(insert(NutritionData), nutrition_inserts)
        if link_inserts:
            await self.db.execute(insert(RecipeIngredient), link_inserts)

        await self.db.flush()
        self.stats.successful_recipes += len(recipe_inserts)

    async def import_dataset(
        self,
        loader: BaseLoader,
        parser: BaseParser,
        source_path: str
    ) -> ImportStats:
        """
        Loads, parses, and imports dataset entries in transaction-safe batches.
        """
        await self.normalizer.initialize_cache()

        batch = []
        for raw_record in loader.load(source_path):
            self.stats.total_processed += 1
            parsed = parser.parse(raw_record)
            if parsed is None:
                self.stats.skipped_malformed += 1
                continue

            batch.append(parsed)
            if len(batch) >= self.batch_size:
                try:
                    async with self.db.begin_nested():
                        await self.import_batch(batch)
                except Exception as e:
                    logger.error("Failed to import batch", error=str(e))
                    self.stats.failed_batches += 1
                    # Re-initialize cache to clear any rolled-back ingredient IDs
                    await self.normalizer.initialize_cache()
                batch.clear()

        # Import remaining
        if batch:
            try:
                async with self.db.begin_nested():
                    await self.import_batch(batch)
            except Exception as e:
                logger.error("Failed to import final batch", error=str(e))
                self.stats.failed_batches += 1
                await self.normalizer.initialize_cache()

        return self.stats
