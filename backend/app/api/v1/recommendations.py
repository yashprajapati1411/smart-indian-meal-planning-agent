from fastapi import APIRouter, Depends
from app.api.deps import (
    get_preference_repository,
    get_recipe_search_service,
    get_ingredient_parser_service,
    get_ranking_service
)
from app.repositories.preference import PreferenceRepository
from app.services.recipe_search import RecipeSearchService
from app.services.ingredient_parser import IngredientParserService
from app.services.ranking import RankingService
from app.schemas.common import SuccessResponse
from app.schemas.recommendation import RecommendationRequest, RecommendationResponse

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])

@router.post("", response_model=SuccessResponse[list[RecommendationResponse]])
async def get_recommendations(
    req: RecommendationRequest,
    preference_repo: PreferenceRepository = Depends(get_preference_repository),
    recipe_search_service: RecipeSearchService = Depends(get_recipe_search_service),
    ingredient_parser: IngredientParserService = Depends(get_ingredient_parser_service),
    ranking_service: RankingService = Depends(get_ranking_service)
):
    # 1. Parse ingredients using IngredientParserService.parse(...)
    raw_text = ",".join(req.ingredients) if req.ingredients else None
    parsed_ingredients = await ingredient_parser.parse(
        raw_text=raw_text,
        selected_ids=[],
        db=None
    )

    # 2. Load preferences if user_id supplied
    preferences = None
    if req.user_id:
        preferences = await preference_repo.get_user_preferences(req.user_id)

    # 3. Search candidates using RecipeSearchService.search_by_ingredients(...)
    candidates, _ = await recipe_search_service.search_by_ingredients(
        ingredients=parsed_ingredients,
        preferences=preferences,
        skip=0,
        limit=req.limit,
        sort_by="newest"
    )

    # 4. Rank candidates
    ranked_recipes = ranking_service.rank(
        recipes=candidates,
        available_ingredients=parsed_ingredients,
        preferences=preferences
    )

    # 7. Convert RankedRecipe objects into RecommendationResponse objects
    response_data = [RecommendationResponse.model_validate(r) for r in ranked_recipes]

    # 8. Return SuccessResponse[list[RecommendationResponse]]
    return SuccessResponse(data=response_data)
