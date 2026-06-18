import uuid
from typing import List, Optional
from app.schemas.conversation import IntentType
from app.schemas.recommendation import RecommendationResponse
from app.schemas.meal_plan import MealPlanResponse
from app.services.recipe_search import RecipeSearchService
from app.services.ranking import RankingService
from app.services.meal_planner import MealPlannerService
from app.models.database import Preference

async def execute_recommendation_tool(
    ingredients: List[str],
    meal_type: Optional[str],
    preferences: Optional[Preference],
    recipe_search: RecipeSearchService,
    ranking_service: RankingService
) -> List[RecommendationResponse]:
    """Wraps the backend recommendation logic."""
    if not ingredients:
        return []
    
    parsed = await recipe_search.ingredient_parser.parse(", ".join(ingredients), [])
    
    recipes = await recipe_search.search_by_ingredients(
        ingredients=parsed,
        meal_type=meal_type,
        limit=20
    )
    
    if not recipes:
        return []
        
    ranked_recipes = await ranking_service.rank(
        recipes=recipes,
        preferences=preferences,
        limit=5
    )
    return ranked_recipes

async def execute_meal_planner_tool(
    days: int,
    ingredients: List[str],
    meal_type: Optional[str],
    user_id: Optional[uuid.UUID],
    meal_planner: MealPlannerService
) -> MealPlanResponse:
    """Wraps the backend meal planning logic."""
    # Note: conversational service currently handles merging days/meal_type. 
    # The node will provide the merged values.
    
    slots = ["breakfast", "lunch", "dinner"]
    if meal_type:
        slots = [meal_type.lower()]
        
    meal_plan_response = await meal_planner.generate_meal_plan(
        user_id=user_id,
        days=days or 1,
        slots=slots,
        available_ingredients=ingredients
    )
    return meal_plan_response
