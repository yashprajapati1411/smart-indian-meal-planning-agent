from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field

class MealPlanRequest(BaseModel):
    user_id: UUID | None = None
    days: int = Field(default=7, ge=1, le=7)
    slots: list[str] = Field(default_factory=lambda: ["breakfast", "lunch", "dinner"])
    available_ingredients: list[str] = Field(default_factory=list)

class ShoppingListItem(BaseModel):
    ingredient_name: str
    amounts: list[str]

class MealPlanRecipe(BaseModel):
    recipe_id: UUID
    name: str
    slug: str
    cuisine: str | None = None
    cooking_time_min: int | None = None
    image_url: str | None = None

class MealSlot(BaseModel):
    slot_name: str
    recipe: MealPlanRecipe

class DailyPlan(BaseModel):
    day: int
    meals: list[MealSlot]

class MealPlanResponse(BaseModel):
    user_id: UUID | None
    days: int
    generated_at: datetime
    total_recipes: int
    schedule: list[DailyPlan]
    shopping_list: list[ShoppingListItem]
