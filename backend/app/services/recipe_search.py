from __future__ import annotations
from uuid import UUID
from app.models.database import Recipe, Preference
from app.repositories.recipe import RecipeRepository
from app.services.ingredient_parser import IngredientParserService
from app.services.types import NormalizedIngredient, SearchFilters

class RecipeSearchService:
    """
    Service for searching and retrieving recipes based on ingredient lists,
    user preferences, and filters.
    """

    def __init__(
        self,
        recipe_repo: RecipeRepository,
        ingredient_parser: IngredientParserService,
    ):
        self.recipe_repo = recipe_repo
        self.ingredient_parser = ingredient_parser

    async def search_by_ingredients(
        self,
        ingredients: list[NormalizedIngredient],
        preferences: Preference | None = None,
        meal_type: str | None = None,
        skip: int = 0,
        limit: int = 20,
        sort_by: str = "newest",
    ) -> list[Recipe]:
        """
        Finds published recipes that contain at least one of the provided ingredients.
        Eager-loads recipe ingredients and nutritional data.
        """
        if not ingredients:
            return []

        # 1. Fetch shallow candidates matching basic preferences (diet_type)
        diet_type = preferences.diet_type if preferences else None
        # Retrieve a broad set of candidates (up to 100) to allow post-filtering
        candidates = await self.recipe_repo.search_recipes(
            diet_type=diet_type,
            meal_type=meal_type,
            sort_by=sort_by,
            limit=100
        )
        if not candidates:
            return []

        candidate_ids = [c.id for c in candidates]

        # 2. Bulk-fetch candidate recipes with full details eager-loaded
        detailed_recipes = await self.recipe_repo.get_recipes_by_ids(candidate_ids)

        # Maintain the original sorted order from the repository search
        recipe_map = {r.id: r for r in detailed_recipes}
        ordered_recipes = [recipe_map[c.id] for c in candidates if c.id in recipe_map]

        # 3. Post-filter recipes: must contain at least one input ingredient name
        input_names = {(ing.name.lower() if hasattr(ing, 'name') else ing.lower()) for ing in ingredients}
        matching_recipes = []

        for recipe in ordered_recipes:
            has_match = False
            for ri in recipe.recipe_ingredients:
                if ri.ingredient and ri.ingredient.name.lower() in input_names:
                    has_match = True
                    break
            if has_match:
                matching_recipes.append(recipe)

        # 4. Apply pagination on the filtered list
        return matching_recipes[skip : skip + limit]

    async def search_by_preferences(
        self,
        preferences: Preference,
        filters: SearchFilters | None = None,
    ) -> list[Recipe]:
        """
        Finds published recipes matching user preference filters.
        Queries recipes for ALL favorite cuisines, merging, deduplicating,
        sorting, and paginating the results in-memory.
        """
        # Resolve filter parameters, falling back to preferences where appropriate
        diet_type = filters.diet_type if (filters and filters.diet_type is not None) else preferences.diet_type
        meal_type = filters.meal_type if filters else None
        max_cooking_time = filters.max_cooking_time if filters else None
        sort_by = filters.sort_by if filters else "newest"
        skip = filters.skip if filters else 0
        limit = filters.limit if filters else 20

        cuisines = filters.cuisines if (filters and filters.cuisines) else preferences.favorite_cuisines

        if not cuisines:
            # Broad search without specific cuisine constraints
            return await self.recipe_repo.search_recipes(
                diet_type=diet_type,
                meal_type=meal_type,
                max_cooking_time=max_cooking_time,
                sort_by=sort_by,
                skip=skip,
                limit=limit,
            )

        # Query once per cuisine and merge
        merged_recipes = []
        seen_ids = set()

        for cuisine in cuisines:
            # Fetch candidates up to 100 for each cuisine
            recipes = await self.recipe_repo.search_recipes(
                cuisine=cuisine,
                diet_type=diet_type,
                meal_type=meal_type,
                max_cooking_time=max_cooking_time,
                sort_by=sort_by,
                limit=100,
            )
            for r in recipes:
                if r.id not in seen_ids:
                    seen_ids.add(r.id)
                    merged_recipes.append(r)

        # Sort the merged list in-memory according to the requested sort order
        if sort_by == "newest":
            merged_recipes.sort(key=lambda r: r.created_at, reverse=True)
        elif sort_by == "cooking_time":
            merged_recipes.sort(key=lambda r: r.cooking_time_min if r.cooking_time_min is not None else 999999)
        elif sort_by == "name":
            merged_recipes.sort(key=lambda r: r.name.lower() if r.name else "")

        # Apply pagination
        return merged_recipes[skip : skip + limit]

    async def get_recipe_detail(self, recipe_id: UUID) -> Recipe | None:
        """
        Retrieves a single recipe by ID with ingredients and nutrition eager-loaded.
        """
        return await self.recipe_repo.get_recipe_with_details(recipe_id)

    async def get_recipe_by_slug(self, slug: str) -> Recipe | None:
        """
        Retrieves a single recipe by its slug with ingredients and nutrition eager-loaded.
        """
        recipe = await self.recipe_repo.get_by_slug(slug)
        if not recipe:
            return None
        return await self.recipe_repo.get_recipe_with_details(recipe.id)
