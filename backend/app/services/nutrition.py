from __future__ import annotations
from app.models.database import Recipe
from app.services.types import NutritionSummary

class NutritionService:
    """
    Service for extracting, aggregating, and filtering nutritional information from recipes.
    Operates completely in-memory on Recipe ORM objects.
    """

    def __init__(self) -> None:
        pass

    def extract_summary(self, recipe: Recipe) -> NutritionSummary | None:
        """
        Extracts a NutritionSummary from recipe.nutrition.
        Returns None if recipe.nutrition is None.
        Casts Decimal fields to float for serialization compatibility.
        """
        if not recipe.nutrition:
            return None

        nd = recipe.nutrition
        return NutritionSummary(
            calories_kcal=float(nd.calories_kcal) if nd.calories_kcal is not None else None,
            protein_g=float(nd.protein_g) if nd.protein_g is not None else None,
            carbohydrates_g=float(nd.carbohydrates_g) if nd.carbohydrates_g is not None else None,
            fat_g=float(nd.fat_g) if nd.fat_g is not None else None,
            fiber_g=float(nd.fiber_g) if nd.fiber_g is not None else None,
        )

    def calculate_totals(self, recipes: list[Recipe]) -> NutritionSummary:
        """
        Sums nutrition values across a list of recipes.
        Skips None values per field (partial data is common).
        Returns a NutritionSummary with totals.
        Returns a zero-filled NutritionSummary if no nutrition data exists.
        """
        totals = {
            "calories_kcal": 0.0,
            "protein_g": 0.0,
            "carbohydrates_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
        }
        for r in recipes:
            if r.nutrition:
                for field in totals.keys():
                    val = getattr(r.nutrition, field)
                    if val is not None:
                        totals[field] += float(val)
        return NutritionSummary(**totals)

    def calculate_averages(self, recipes: list[Recipe]) -> NutritionSummary:
        """
        Calculates per-recipe average nutrition values across a list of recipes.
        Uses the count of recipes that have nutrition data (not total list length)
        to avoid skewing averages with null rows.
        """
        totals = {
            "calories_kcal": 0.0,
            "protein_g": 0.0,
            "carbohydrates_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
        }
        counts = {
            "calories_kcal": 0,
            "protein_g": 0,
            "carbohydrates_g": 0,
            "fat_g": 0,
            "fiber_g": 0,
        }
        for r in recipes:
            if r.nutrition:
                for field in totals.keys():
                    val = getattr(r.nutrition, field)
                    if val is not None:
                        totals[field] += float(val)
                        counts[field] += 1

        averages = {}
        for field in totals.keys():
            if counts[field] > 0:
                averages[field] = totals[field] / counts[field]
            else:
                averages[field] = 0.0

        return NutritionSummary(**averages)

    def filter_by_calorie_range(
        self,
        recipes: list[Recipe],
        min_kcal: float | None = None,
        max_kcal: float | None = None,
    ) -> list[Recipe]:
        """
        Filters a list of Recipe objects by calories_kcal range.
        Recipes with no nutrition data pass through (not excluded).
        Both min_kcal and max_kcal are optional.
        """
        filtered = []
        for r in recipes:
            if not r.nutrition:
                filtered.append(r)
                continue
            cal = r.nutrition.calories_kcal
            if cal is None:
                filtered.append(r)
                continue
            cal_val = float(cal)
            if min_kcal is not None and cal_val < min_kcal:
                continue
            if max_kcal is not None and cal_val > max_kcal:
                continue
            filtered.append(r)
        return filtered

    def filter_by_protein_range(
        self,
        recipes: list[Recipe],
        min_protein_g: float | None = None,
        max_protein_g: float | None = None,
    ) -> list[Recipe]:
        """
        Filters a list of Recipe objects by protein_g range.
        Recipes with no nutrition data pass through (not excluded).
        Both min_protein_g and max_protein_g are optional.
        """
        filtered = []
        for r in recipes:
            if not r.nutrition:
                filtered.append(r)
                continue
            prot = r.nutrition.protein_g
            if prot is None:
                filtered.append(r)
                continue
            prot_val = float(prot)
            if min_protein_g is not None and prot_val < min_protein_g:
                continue
            if max_protein_g is not None and prot_val > max_protein_g:
                continue
            filtered.append(r)
        return filtered
