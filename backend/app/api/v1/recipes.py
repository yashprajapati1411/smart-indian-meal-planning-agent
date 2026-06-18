from fastapi import APIRouter, Depends, HTTPException, Query
from uuid import UUID
from app.api.deps import get_recipe_repository, get_recipe_search_service, get_ingredient_parser_service
from app.repositories.recipe import RecipeRepository
from app.services.recipe_search import RecipeSearchService
from app.services.ingredient_parser import IngredientParserService
from app.services.types import SearchFilters
from app.schemas.common import SuccessResponse, PaginatedResponse, PaginationMeta
from app.schemas.recipe import RecipeResponse, RecipeDetailResponse, RecipeSearchQuery

router = APIRouter(prefix="/recipes", tags=["Recipes"])

@router.get("/search", response_model=PaginatedResponse[RecipeResponse])
async def search_recipes(
    ingredients: str | None = Query(None, description="Comma-separated ingredients"),
    cuisine: str | None = Query(None, description="Preferred cuisine"),
    diet_type: str | None = Query(None, description="Dietary preference"),
    max_kcal: float | None = Query(None, description="Maximum calories limit"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search_service: RecipeSearchService = Depends(get_recipe_search_service),
    ingredient_parser: IngredientParserService = Depends(get_ingredient_parser_service),
    recipe_repo: RecipeRepository = Depends(get_recipe_repository)
):
    skip = (page - 1) * page_size
    
    if ingredients:
        parsed_ingredients = await ingredient_parser.parse(raw_text=ingredients, selected_ids=[])
        from app.models.database import Preference
        pref = Preference(diet_type=diet_type) if diet_type else None
        
        results = await search_service.search_by_ingredients(
            ingredients=parsed_ingredients,
            preferences=pref,
            skip=skip,
            limit=page_size
        )
    else:
        results = await recipe_repo.search_recipes(
            cuisine=cuisine,
            diet_type=diet_type,
            skip=skip,
            limit=page_size
        )
    
    has_next = len(results) == page_size
    has_previous = page > 1
    
    return PaginatedResponse(
        data=[RecipeResponse.model_validate(r) for r in results],
        pagination=PaginationMeta(
            page=page,
            page_size=page_size,
            total_count=0, # total_count not currently supported by repo search
            has_next=has_next,
            has_previous=has_previous
        )
    )

@router.get("/id/{recipe_id}", response_model=SuccessResponse[RecipeResponse])
async def get_recipe_by_id(
    recipe_id: UUID,
    repo: RecipeRepository = Depends(get_recipe_repository)
):
    recipe = await repo.get(recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
    return SuccessResponse(data=RecipeResponse.model_validate(recipe))

@router.get("/{slug}", response_model=SuccessResponse[RecipeResponse])
async def get_recipe_by_slug(
    slug: str,
    repo: RecipeRepository = Depends(get_recipe_repository)
):
    recipe = await repo.get_by_slug(slug)
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
    return SuccessResponse(data=RecipeResponse.model_validate(recipe))

@router.get("/{slug}/details", response_model=SuccessResponse[RecipeDetailResponse])
async def get_recipe_details(
    slug: str,
    repo: RecipeRepository = Depends(get_recipe_repository)
):
    # Retrieve complete recipe including related tables like ingredients/nutrition
    base_recipe = await repo.get_by_slug(slug)
    if not base_recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
        
    recipe = await repo.get_recipe_with_details(base_recipe.id)
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe details not found")
        
    # Map base attributes using RecipeResponse
    base_data = RecipeResponse.model_validate(recipe).model_dump()
    
    # Manually map nested ingredients from recipe_ingredients
    mapped_ingredients = []
    for ri in recipe.recipe_ingredients:
        mapped_ingredients.append({
            "name": ri.ingredient.name if ri.ingredient else "Unknown",
            "quantity": ri.quantity,
            "unit": ri.unit,
            "preparation": ri.preparation,
            "is_optional": ri.is_optional
        })
    
    # Nutrition is eagerly loaded
    nutrition_data = None
    if recipe.nutrition:
        nut = recipe.nutrition[0] if isinstance(recipe.nutrition, list) and len(recipe.nutrition) > 0 else recipe.nutrition
        if not isinstance(nut, list):
            nutrition_data = {
                "calories_kcal": nut.calories_kcal,
                "protein_g": nut.protein_g,
                "carbohydrates_g": nut.carbohydrates_g,
                "fat_g": nut.fat_g,
                "fiber_g": nut.fiber_g,
                "sodium_mg": nut.sodium_mg,
                "sugar_g": nut.sugar_g
            }
            
    detail_data = RecipeDetailResponse(
        **base_data,
        instructions=recipe.instructions,
        ingredients=mapped_ingredients,
        nutrition=nutrition_data
    )
    
    return SuccessResponse(data=detail_data)
