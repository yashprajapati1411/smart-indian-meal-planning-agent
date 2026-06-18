from pydantic import BaseModel, Field, ConfigDict
from uuid import UUID

class PreferenceUpdate(BaseModel):
    diet_type: str = Field(default="vegetarian", description="Dietary choice, e.g. vegetarian, non_vegetarian, vegan, eggetarian")
    spice_level: str = Field(default="medium", description="Spice preference, e.g. mild, medium, spicy")
    favorite_cuisines: list[str] = Field(default_factory=list, description="Cuisines preferred by the user")
    health_goals: list[str] = Field(default_factory=list, description="Health alignment goals, e.g. weight_loss, high_protein")
    allergies: list[str] = Field(default_factory=list, description="List of allergens user reacts to")
    disliked_ingredients: list[str] = Field(default_factory=list, description="Ingredients user wants to exclude entirely")

class PreferenceResponse(BaseModel):
    user_id: UUID
    diet_type: str
    spice_level: str
    favorite_cuisines: list[str]
    health_goals: list[str]
    allergies: list[str]
    disliked_ingredients: list[str]

    model_config = ConfigDict(from_attributes=True)
