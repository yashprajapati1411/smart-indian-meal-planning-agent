from __future__ import annotations
import json
import re
from typing import Any
from app.ingestion.parsers.base import BaseParser
from app.ingestion.types import ParsedRecipe, ParsedIngredient

class KaggleParser(BaseParser):
    """
    Parser implementation matching the standard Kaggle recipe dataset columns.
    Excludes recipes with missing mandatory fields or negative nutrition values.
    """

    def _parse_duration(self, val: Any) -> int | None:
        if val is None or val == "":
            return None
        val_str = str(val).strip()
        if val_str.isdigit():
            return int(val_str)
        # Parse ISO 8601 duration (e.g., PT15M, PT1H20M, PT2H)
        pattern = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?")
        match = pattern.match(val_str)
        if match:
            hours = int(match.group(1)) if match.group(1) else 0
            minutes = int(match.group(2)) if match.group(2) else 0
            return hours * 60 + minutes
        # Fallback digits extraction
        digits = "".join([c for c in val_str if c.isdigit()])
        if digits:
            try:
                return int(digits)
            except ValueError:
                pass
        return None

    def _parse_float(self, val: Any) -> float | None:
        if val is None or val == "":
            return None
        val_str = str(val).strip()
        try:
            return float(val_str)
        except ValueError:
            pass
        # Handle fractions like "1/2" or "1 1/2"
        if "/" in val_str:
            try:
                parts = val_str.split()
                if len(parts) == 2:
                    whole = float(parts[0])
                    frac = parts[1].split("/")
                    return whole + float(frac[0]) / float(frac[1])
                elif len(parts) == 1:
                    frac = parts[0].split("/")
                    return float(frac[0]) / float(frac[1])
            except (ValueError, ZeroDivisionError, IndexError):
                pass
        return None

    def _parse_list(self, val: Any) -> list[str]:
        if not val:
            return []
        if isinstance(val, list):
            return [str(x).strip() for x in val if x]
        val_str = str(val).strip()
        if val_str.startswith("[") and val_str.endswith("]"):
            try:
                parsed = json.loads(val_str)
                if isinstance(parsed, list):
                    return [str(x).strip() for x in parsed if x]
            except Exception:
                pass
        # Comma-separated fallback
        return [x.strip() for x in val_str.split(",") if x.strip()]

    def parse(self, raw_record: dict) -> ParsedRecipe | None:
        """
        Parses raw record dictionary.
        Returns None if critical fields are missing, or if any nutrition field is negative.
        """
        # Resolve key fields with fallbacks
        name = raw_record.get("Name") or raw_record.get("recipe_name") or raw_record.get("name")
        if not name or not str(name).strip():
            return None

        # Resolve instructions
        instr = raw_record.get("RecipeInstructions") or raw_record.get("instructions") or raw_record.get("steps")
        if not instr:
            return None

        if isinstance(instr, list):
            instructions = "\n".join([str(x).strip() for x in instr if x])
        else:
            instructions = str(instr).strip()

        if not instructions:
            return None

        # Resolve cuisine (mandatory in model, default to "Indian" or "Unknown")
        cuisine = raw_record.get("Cuisine") or raw_record.get("cuisine") or raw_record.get("recipe_cuisine")
        cuisine = str(cuisine).strip() if cuisine else "Unknown"

        # Resolve meal type
        meal_raw = raw_record.get("RecipeCategory") or raw_record.get("category") or raw_record.get("meal_type")
        meal_type = "any"
        if meal_raw:
            meal_clean = str(meal_raw).strip().lower()
            if meal_clean in ("breakfast", "lunch", "dinner", "snack", "any"):
                meal_type = meal_clean

        # Parse basic integer values
        cooking_time = self._parse_duration(raw_record.get("CookTime") or raw_record.get("cooking_time_min"))
        servings = self._parse_duration(raw_record.get("RecipeServings") or raw_record.get("servings"))
        if servings is not None and servings < 1:
            servings = 1  # Clamp to valid range

        # Resolve diet type
        diet_raw = raw_record.get("DietType") or raw_record.get("diet_type")
        diet_type = "vegetarian"
        if diet_raw:
            diet_clean = str(diet_raw).strip().lower()
            if diet_clean in ("vegetarian", "non_vegetarian", "vegan", "eggetarian"):
                diet_type = diet_clean

        # Validate and parse nutrition
        calories = self._parse_float(raw_record.get("Calories") or raw_record.get("calories_kcal"))
        protein = self._parse_float(raw_record.get("ProteinContent") or raw_record.get("protein_g"))
        carbs = self._parse_float(raw_record.get("CarbohydrateContent") or raw_record.get("carbohydrates_g"))
        fat = self._parse_float(raw_record.get("FatContent") or raw_record.get("fat_g"))
        fiber = self._parse_float(raw_record.get("FiberContent") or raw_record.get("fiber_g"))
        sodium = self._parse_float(raw_record.get("SodiumContent") or raw_record.get("sodium_mg"))
        sugar = self._parse_float(raw_record.get("SugarContent") or raw_record.get("sugar_g"))

        # Nutrition range validation (must be >= 0)
        nutrition_values = [calories, protein, carbs, fat, fiber]
        if any(val is not None and val < 0 for val in nutrition_values):
            return None  # Skip negative nutrition values as malformed record

        # Parse ingredients
        ing_parts = self._parse_list(raw_record.get("RecipeIngredientParts") or raw_record.get("ingredients"))
        ing_quants = self._parse_list(raw_record.get("RecipeIngredientQuantities") or raw_record.get("quantities"))

        parsed_ingredients = []
        for idx, ing_name in enumerate(ing_parts):
            if not ing_name or not ing_name.strip():
                continue
            # Fetch matching quantity if available
            quant_str = ing_quants[idx] if idx < len(ing_quants) else None
            quantity = self._parse_float(quant_str)

            # Extract units from quantity if letters are appended (e.g. "200g" -> quantity=200, unit="grams")
            unit = None
            if quant_str:
                quant_str_lower = str(quant_str).strip().lower()
                if "gram" in quant_str_lower or quant_str_lower.endswith("g"):
                    unit = "grams"
                elif "kg" in quant_str_lower:
                    unit = "kg"
                elif "ml" in quant_str_lower:
                    unit = "ml"
                elif "cup" in quant_str_lower:
                    unit = "cups"
                elif "tbsp" in quant_str_lower:
                    unit = "tbsp"
                elif "tsp" in quant_str_lower:
                    unit = "tsp"
                elif "piece" in quant_str_lower:
                    unit = "pieces"

            parsed_ingredients.append(
                ParsedIngredient(
                    name=ing_name.strip(),
                    quantity=quantity,
                    unit=unit,
                    preparation=None,
                    is_optional=False,
                    sort_order=idx + 1
                )
            )

        return ParsedRecipe(
            name=str(name).strip(),
            instructions=instructions,
            cuisine=cuisine,
            meal_type=meal_type,
            cooking_time_min=cooking_time,
            servings=servings,
            source_url=str(raw_record.get("source_url")).strip() if raw_record.get("source_url") else None,
            image_url=str(raw_record.get("image_url")).strip() if raw_record.get("image_url") else None,
            diet_type=diet_type,
            is_published=True,
            ingredients=parsed_ingredients,
            calories_kcal=calories,
            protein_g=protein,
            carbohydrates_g=carbs,
            fat_g=fat,
            fiber_g=fiber,
            sodium_mg=sodium,
            sugar_g=sugar
        )
