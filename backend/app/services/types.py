from __future__ import annotations
from dataclasses import dataclass, field
from uuid import UUID

@dataclass
class NormalizedIngredient:
    name: str                # canonical name from DB, or raw input if unresolved
    raw_input: str           # original token from user
    id: UUID | None = None   # None if unresolved
    slug: str | None = None  # None if unresolved

@dataclass
class NutritionSummary:
    calories_kcal: float | None = None
    protein_g: float | None = None
    carbohydrates_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None

@dataclass
class RankedRecipe:
    recipe_id: UUID
    name: str
    slug: str
    cuisine: str
    match_score: float
    ingredient_match_pct: float
    matching_ingredient_names: list[str]
    missing_ingredient_names: list[str]
    diet_type: str | None = None
    cooking_time_min: int | None = None
    image_url: str | None = None
    nutrition_summary: NutritionSummary | None = None

@dataclass
class SearchFilters:
    diet_type: str | None = None
    cuisines: list[str] = field(default_factory=list)  # ALL favorite cuisines
    meal_type: str | None = None
    max_cooking_time: int | None = None
    min_kcal: float | None = None
    max_kcal: float | None = None
    min_protein_g: float | None = None
    max_protein_g: float | None = None
    sort_by: str = "newest"
    skip: int = 0
    limit: int = 20
