from pydantic import BaseModel, ConfigDict
from uuid import UUID
from typing import Optional

class RecipeSearchQuery(BaseModel):
    query: str | None = None
    ingredients: str | None = None # Comma-separated list
    cuisine: str | None = None
    max_calories: float | None = None
    page: int = 1
    page_size: int = 20

class RecipeIngredientResponse(BaseModel):
    name: str
    quantity: float | None = None
    unit: str | None = None
    preparation: str | None = None
    is_optional: bool = False

class NutritionSummaryResponse(BaseModel):
    calories_kcal: float | None = None
    protein_g: float | None = None
    carbohydrates_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sodium_mg: float | None = None
    sugar_g: float | None = None

    model_config = ConfigDict(from_attributes=True)

class RecipeResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    cuisine: str | None = None
    meal_type: str | None = None
    cooking_time_min: int | None = None
    servings: int | None = None
    image_url: str | None = None

    model_config = ConfigDict(from_attributes=True)

class RecipeDetailResponse(RecipeResponse):
    instructions: str
    ingredients: list[RecipeIngredientResponse]
    nutrition: NutritionSummaryResponse | None = None

    model_config = ConfigDict(from_attributes=True)
