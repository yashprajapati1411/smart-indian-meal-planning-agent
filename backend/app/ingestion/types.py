from __future__ import annotations
from dataclasses import dataclass, field
from uuid import UUID

@dataclass
class ParsedIngredient:
    name: str
    quantity: float | None = None
    unit: str | None = None
    preparation: str | None = None
    is_optional: bool = False
    sort_order: int = 0

@dataclass
class ParsedRecipe:
    name: str
    instructions: str
    cuisine: str
    meal_type: str = "any"
    cooking_time_min: int | None = None
    servings: int | None = None
    source_url: str | None = None
    image_url: str | None = None
    diet_type: str = "vegetarian"
    is_published: bool = True
    ingredients: list[ParsedIngredient] = field(default_factory=list)
    calories_kcal: float | None = None
    protein_g: float | None = None
    carbohydrates_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sodium_mg: float | None = None
    sugar_g: float | None = None

@dataclass
class ImportStats:
    total_processed: int = 0
    successful_recipes: int = 0
    skipped_duplicates: int = 0
    skipped_malformed: int = 0
    failed_batches: int = 0
