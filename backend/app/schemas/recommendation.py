from pydantic import BaseModel, ConfigDict, Field
from uuid import UUID
from app.schemas.recipe import NutritionSummaryResponse

class RecommendationRequest(BaseModel):
    user_id: UUID | None = Field(default=None, description="Optional user ID for personalized recommendations")
    ingredients: list[str] = Field(..., description="List of ingredient names to base recommendations on")
    limit: int = Field(default=20, ge=1, le=100, description="Number of recommendations to return (1-100)")

class RecommendationResponse(BaseModel):
    recipe_id: UUID
    name: str
    slug: str
    cuisine: str
    match_score: float
    ingredient_match_pct: float
    matching_ingredient_names: list[str]
    missing_ingredient_names: list[str]
    diet_type: str | None = Field(default=None, description="Recipe diet type, matches database Enum")
    cooking_time_min: int | None = Field(default=None, description="Cooking time in minutes")
    image_url: str | None = Field(default=None, description="Recipe image URL")
    nutrition_summary: NutritionSummaryResponse | None = Field(default=None, description="Recipe nutrition summary")

    model_config = ConfigDict(from_attributes=True)

