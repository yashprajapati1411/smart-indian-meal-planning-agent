from __future__ import annotations
from datetime import datetime, timezone
from uuid import UUID
from typing import Optional

from app.models.database import Recipe, Preference
from app.repositories.preference import PreferenceRepository
from app.services.recipe_search import RecipeSearchService
from app.services.ranking import RankingService
from app.services.shopping_list import ShoppingListService
from app.services.types import RankedRecipe, SearchFilters
from app.schemas.meal_plan import (
    MealPlanResponse,
    DailyPlan,
    MealSlot,
    MealPlanRecipe,
    ShoppingListItem
)

class MealPlannerService:
    """
    Service for generating personalized meal plans and consolidated shopping lists.
    Orchestrates recipe searching, ranking, slot allocation, and ingredient aggregation.
    """

    def __init__(
        self,
        recipe_search: RecipeSearchService,
        ranking: RankingService,
        shopping_list: ShoppingListService,
        preference_repo: PreferenceRepository
    ):
        self.recipe_search = recipe_search
        self.ranking = ranking
        self.shopping_list = shopping_list
        self.preference_repo = preference_repo

    async def generate_candidate_pool(
        self,
        user_id: Optional[UUID],
        available_ingredients: list[str]
    ) -> tuple[list[RankedRecipe], dict[UUID, Recipe], Optional[Preference]]:
        """
        Loads user preferences and retrieves a pool of candidate recipes,
        fully loaded and ranked.
        """
        # 1. Load preferences if user_id is provided
        preferences = None
        if user_id:
            preferences = await self.preference_repo.get_user_preferences(user_id)

        # 2. Search candidates
        if available_ingredients:
            # Join ingredients into comma-separated text for parser
            raw_text = ", ".join(available_ingredients)
            parsed_ingredients = await self.recipe_search.ingredient_parser.parse(raw_text, [])
            
            # Eager-loaded candidates
            recipes = await self.recipe_search.search_by_ingredients(
                ingredients=parsed_ingredients,
                preferences=preferences,
                limit=100
            )
            # Rank recipes
            ranked_candidates = self.ranking.rank(recipes, parsed_ingredients, preferences)
            recipe_map = {r.id: r for r in recipes}
        else:
            # No available ingredients, search by preferences or search all
            if preferences:
                candidates = await self.recipe_search.search_by_preferences(
                    preferences=preferences,
                    filters=SearchFilters(limit=100)
                )
            else:
                candidates = await self.recipe_search.recipe_repo.search_recipes(limit=100)

            # Eager-load recipe ingredients and nutrition details
            recipe_ids = [c.id for c in candidates]
            detailed_recipes = await self.recipe_search.recipe_repo.get_recipes_by_ids(recipe_ids)
            
            # Maintain original order of candidates from search
            recipe_map = {r.id: r for r in detailed_recipes}
            ordered_recipes = [recipe_map[cid] for cid in recipe_ids if cid in recipe_map]
            
            # Rank recipes with no specific ingredient overlap (ranked on cuisine/diet bonus, etc)
            ranked_candidates = self.ranking.rank(ordered_recipes, [], preferences)

        return ranked_candidates, recipe_map, preferences

    def allocate_meals(
        self,
        ranked_candidates: list[RankedRecipe],
        recipe_map: dict[UUID, Recipe],
        days: int,
        slots: list[str]
    ) -> list[DailyPlan]:
        """
        Distributes candidate recipes into daily meal slots using:
        - Meal-type matching/filtering.
        - Fallback to other ranked recipes if no meal-type match.
        - Same-day and overall repetition avoidance.
        """
        if not ranked_candidates:
            return [DailyPlan(day=d, meals=[]) for d in range(1, days + 1)]

        # Map to find a recipe's original rank quickly
        ranked_index_map = {c.recipe_id: idx for idx, c in enumerate(ranked_candidates)}
        
        # Track how many times each recipe has been assigned overall
        assigned_counts = {c.recipe_id: 0 for c in ranked_candidates}

        schedule = []

        def is_meal_type_match(recipe_meal_type: str | None, slot_name: str) -> bool:
            if not recipe_meal_type:
                return False
            r_type = recipe_meal_type.lower()
            s_name = slot_name.lower().strip()
            if r_type == "any":
                return True
            return r_type == s_name

        for d in range(1, days + 1):
            day_meals = []
            day_assigned = set()

            for s in slots:
                # 1. Split candidate pool into matching and non-matching tiers
                matching_tier = []
                fallback_tier = []

                for c in ranked_candidates:
                    recipe = recipe_map.get(c.recipe_id)
                    meal_type = recipe.meal_type if recipe else None
                    
                    if is_meal_type_match(meal_type, s):
                        matching_tier.append(c)
                    else:
                        fallback_tier.append(c)

                # Sorting key to choose candidate:
                # 1. Was it selected today? (0 if no, 1 if yes - penalty to avoid same-day repetition)
                # 2. How many times has it been assigned overall? (lower is better)
                # 3. Original rank index (lower/highest-ranked is better)
                def get_sort_key(candidate: RankedRecipe):
                    selected_today = 1 if candidate.recipe_id in day_assigned else 0
                    overall_count = assigned_counts[candidate.recipe_id]
                    rank_idx = ranked_index_map[candidate.recipe_id]
                    return (selected_today, overall_count, rank_idx)

                selected = None
                if matching_tier:
                    selected = min(matching_tier, key=get_sort_key)
                elif fallback_tier:
                    selected = min(fallback_tier, key=get_sort_key)

                if selected:
                    assigned_counts[selected.recipe_id] += 1
                    day_assigned.add(selected.recipe_id)
                    
                    day_meals.append(
                        MealSlot(
                            slot_name=s,
                            recipe=MealPlanRecipe(
                                recipe_id=selected.recipe_id,
                                name=selected.name,
                                slug=selected.slug,
                                cuisine=selected.cuisine,
                                cooking_time_min=selected.cooking_time_min,
                                image_url=selected.image_url
                            )
                        )
                    )

            schedule.append(DailyPlan(day=d, meals=day_meals))

        return schedule

    def build_shopping_list(
        self,
        schedule: list[DailyPlan],
        recipe_map: dict[UUID, Recipe]
    ) -> list[ShoppingListItem]:
        """
        Consolidates and aggregates non-optional ingredients from the selected recipes.
        """
        # Collect all selected recipe objects
        selected_recipes = []
        for day in schedule:
            for slot in day.meals:
                recipe_obj = recipe_map.get(slot.recipe.recipe_id)
                if recipe_obj:
                    selected_recipes.append(recipe_obj)

        raw_list = self.shopping_list.build_shopping_list(selected_recipes)
        
        # Convert list of dicts to Pydantic objects
        return [ShoppingListItem(**item) for item in raw_list]

    def build_response(
        self,
        user_id: Optional[UUID],
        days: int,
        schedule: list[DailyPlan],
        shopping_list: list[ShoppingListItem]
    ) -> MealPlanResponse:
        """
        Wraps the generated schedule and shopping list into a MealPlanResponse.
        """
        # Calculate unique recipes used
        unique_recipe_ids = {
            slot.recipe.recipe_id
            for day in schedule
            for slot in day.meals
        }

        return MealPlanResponse(
            user_id=user_id,
            days=days,
            generated_at=datetime.now(timezone.utc),
            total_recipes=len(unique_recipe_ids),
            schedule=schedule,
            shopping_list=shopping_list
        )

    async def generate_meal_plan(
        self,
        user_id: Optional[UUID],
        days: int,
        slots: list[str],
        available_ingredients: list[str]
    ) -> MealPlanResponse:
        """
        Main entry point for meal plan generation.
        """
        # 1. Generate candidate pool
        ranked_candidates, recipe_map, _ = await self.generate_candidate_pool(
            user_id=user_id,
            available_ingredients=available_ingredients
        )

        # 2. Allocate recipes to slots
        schedule = self.allocate_meals(
            ranked_candidates=ranked_candidates,
            recipe_map=recipe_map,
            days=days,
            slots=slots
        )

        # 3. Aggregate shopping list
        shopping_list = self.build_shopping_list(
            schedule=schedule,
            recipe_map=recipe_map
        )

        # 4. Construct final response
        return self.build_response(
            user_id=user_id,
            days=days,
            schedule=schedule,
            shopping_list=shopping_list
        )
