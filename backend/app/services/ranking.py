from __future__ import annotations
from app.models.database import Recipe, Preference
from app.services.nutrition import NutritionService
from app.services.types import RankedRecipe, NormalizedIngredient

class RankingService:
    """
    Ranks recipes in-memory based on available ingredients and user preferences.
    This service is entirely repository-free.
    """

    def __init__(self, nutrition_service: NutritionService):
        self.nutrition_service = nutrition_service

    def _ingredient_overlap(
        self,
        recipe: Recipe,
        available_ingredients: list[NormalizedIngredient],
    ) -> tuple[float, list[str], list[str]]:
        """
        Computes what fraction of the recipe's required (non-optional) ingredients
        are covered by available_ingredients.
        Matching is case-insensitive on ingredient.name.
        Returns (overlap_pct, matching_names, missing_names).
        """
        required_ingredients = [ri for ri in recipe.recipe_ingredients if not ri.is_optional]
        if not required_ingredients:
            return 0.0, [], []

        available_names = {ing.name.lower() for ing in available_ingredients if ing.name}
        matching_names = []
        missing_names = []

        for ri in required_ingredients:
            if ri.ingredient and ri.ingredient.name:
                ing_name = ri.ingredient.name
                if ing_name.lower() in available_names:
                    matching_names.append(ing_name)
                else:
                    missing_names.append(ing_name)
            else:
                # Handle edge case where ingredient model relation is missing
                missing_names.append("Unknown Ingredient")

        overlap_pct = len(matching_names) / len(required_ingredients)
        return overlap_pct, matching_names, missing_names

    def _cuisine_bonus(self, recipe: Recipe, preferences: Preference | None) -> float:
        """
        Returns 1.0 if recipe.cuisine matches any entry in preferences.favorite_cuisines
        (case-insensitive). Returns 0.0 otherwise or if preferences is None.
        """
        if not preferences or not preferences.favorite_cuisines:
            return 0.0
        fav_cuisines = {c.lower() for c in preferences.favorite_cuisines if c}
        if recipe.cuisine and recipe.cuisine.lower() in fav_cuisines:
            return 1.0
        return 0.0

    def _diet_bonus(self, recipe: Recipe, preferences: Preference | None) -> float:
        """
        Returns 1.0 if recipe.diet_type matches preferences.diet_type exactly.
        Returns 0.5 if recipe.diet_type is None (unknown — partial credit).
        Returns 0.0 if there is a mismatch or preferences is None.
        """
        if not preferences or not preferences.diet_type:
            return 0.0
        if recipe.diet_type is None:
            return 0.5
        if recipe.diet_type == preferences.diet_type:
            return 1.0
        return 0.0

    def _cooking_time_penalty(self, recipe: Recipe, preferences: Preference | None) -> float:
        """
        Returns a normalized penalty 0.0–1.0 based on cooking_time_min.
        Ceiling is 120 minutes. penalty = min(cooking_time_min, 120) / 120.
        Returns 0.0 if cooking_time_min is None (unknown time — no penalty).
        """
        if recipe.cooking_time_min is None or recipe.cooking_time_min <= 0:
            return 0.0
        return min(recipe.cooking_time_min, 120) / 120.0

    def _contains_disallowed(self, recipe: Recipe, disallowed_names: list[str]) -> bool:
        """
        Returns True if any ingredient in recipe.recipe_ingredients has a name
        (case-insensitive) matching any entry in disallowed_names.
        """
        if not disallowed_names:
            return False
        disallowed_set = {name.lower() for name in disallowed_names if name}
        for ri in recipe.recipe_ingredients:
            if ri.ingredient and ri.ingredient.name and ri.ingredient.name.lower() in disallowed_set:
                return True
        return False

    def _score_recipe(
        self,
        recipe: Recipe,
        available_ingredients: list[NormalizedIngredient],
        preferences: Preference | None,
    ) -> RankedRecipe:
        """
        Computes the composite match_score for a single recipe and constructs
        a RankedRecipe dataclass.
        """
        overlap_pct, matching, missing = self._ingredient_overlap(recipe, available_ingredients)
        cuisine_bonus = self._cuisine_bonus(recipe, preferences)
        diet_bonus = self._diet_bonus(recipe, preferences)
        time_penalty = self._cooking_time_penalty(recipe, preferences)

        score = (
            (0.55 * overlap_pct)
            + (0.20 * cuisine_bonus)
            + (0.15 * diet_bonus)
            - (0.10 * time_penalty)
        )

        nutrition_summary = self.nutrition_service.extract_summary(recipe)

        return RankedRecipe(
            recipe_id=recipe.id,
            name=recipe.name,
            slug=recipe.slug,
            cuisine=recipe.cuisine,
            match_score=round(score, 4),
            ingredient_match_pct=overlap_pct,
            matching_ingredient_names=matching,
            missing_ingredient_names=missing,
            diet_type=recipe.diet_type,
            cooking_time_min=recipe.cooking_time_min,
            image_url=recipe.image_url,
            nutrition_summary=nutrition_summary,
        )

    def rank(
        self,
        recipes: list[Recipe],
        available_ingredients: list[NormalizedIngredient],
        preferences: Preference | None = None,
        hard_filter_allergies: bool = True,
        hard_filter_disliked: bool = True,
    ) -> list[RankedRecipe]:
        """
        Applies hard filters (allergies and disliked ingredients) and then
        scores and ranks the remaining recipes.
        """
        filtered_recipes = recipes

        # 1. Hard filter: allergies
        if hard_filter_allergies and preferences and preferences.allergies:
            filtered_recipes = [
                r for r in filtered_recipes
                if not self._contains_disallowed(r, preferences.allergies)
            ]

        # 2. Hard filter: disliked ingredients
        if hard_filter_disliked and preferences and preferences.disliked_ingredients:
            filtered_recipes = [
                r for r in filtered_recipes
                if not self._contains_disallowed(r, preferences.disliked_ingredients)
            ]

        # 3. Score and rank
        ranked = [self._score_recipe(r, available_ingredients, preferences) for r in filtered_recipes]
        # Sort by match_score DESC
        ranked.sort(key=lambda x: x.match_score, reverse=True)

        return ranked
