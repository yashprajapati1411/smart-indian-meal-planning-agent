from __future__ import annotations
import re
from typing import Any
from app.ingestion.parsers.base import BaseParser
from app.ingestion.types import ParsedRecipe, ParsedIngredient
from app.ingestion.normalizers.ingredient_normalizer import IngredientNormalizer

class IndianFoodParser(BaseParser):
    """
    Parser for the Cleaned_Indian_Food_Dataset.csv.
    Implements deterministic diet and meal type inference.
    """

    def __init__(self, normalizer: IngredientNormalizer):
        self.normalizer = normalizer

    def _parse_float(self, val: Any) -> float | None:
        if val is None or val == "":
            return None
        val_str = str(val).strip()
        try:
            return float(val_str)
        except ValueError:
            pass
        return None

    def _parse_list(self, val: Any) -> list[str]:
        if not val:
            return []
        val_str = str(val).strip()
        return [x.strip() for x in val_str.split(",") if x.strip()]

    def _infer_diet_type(self, record: dict, ingredients: list[str]) -> str:
        # 1. Dedicated dataset column (just in case it exists in future updates)
        diet_raw = record.get("DietType") or record.get("diet_type")
        if diet_raw:
            diet_clean = str(diet_raw).strip().lower()
            if diet_clean in ("vegetarian", "non_vegetarian", "vegan", "eggetarian"):
                return diet_clean

        # 2 & 3. Infer from normalized ingredients and recipe name
        non_veg_keywords = {"chicken", "mutton", "fish", "prawn", "prawns", "shrimp", "meat", "beef", "pork", "seafood", "crab"}
        egg_keywords = {"egg", "eggs", "omelette", "anda"}
        veg_keywords = {"paneer", "aloo", "dal", "chana", "rajma", "gobi", "bhindi", "baingan", "palak", "tofu", "veg ", "vegetarian"}

        has_meat = False
        has_egg = False
        has_veg_indicator = False

        # Scan ingredients
        for ing in ingredients:
            name = self.normalizer.clean_name(ing).lower()
            if any(k in name for k in non_veg_keywords):
                has_meat = True
            if any(k in name for k in egg_keywords):
                has_egg = True
            if any(k in name for k in veg_keywords):
                has_veg_indicator = True

        # Scan name
        recipe_name = str(record.get("TranslatedRecipeName", "")).lower()
        if any(k in recipe_name for k in non_veg_keywords):
            has_meat = True
        if any(k in recipe_name for k in egg_keywords):
            has_egg = True
        if any(k in recipe_name for k in veg_keywords):
            has_veg_indicator = True

        if has_meat:
            return "non_vegetarian"
        if has_egg:
            return "eggetarian"

        # We need supporting evidence for vegetarian, else fallback to 'any'
        if has_veg_indicator:
            return "vegetarian"

        # 4. Inconclusive fallback to neutral value (diet_type enum doesn't have 'any' or 'unknown' currently, wait let me check the enum schema)
        # Looking back at Alembic migration:
        # sa.Enum('vegetarian', 'non_vegetarian', 'vegan', 'eggetarian', name='diet_type_enum')
        # Wait, the enum ONLY has vegetarian, non_vegetarian, vegan, eggetarian! There is NO 'any' or 'unknown' in the schema!
        # If the schema has no 'any', but it is nullable: sa.Column('diet_type', sa.Enum(...), nullable=True)
        # So the neutral value is `None`.
        return None

    def _infer_meal_type(self, record: dict) -> str:
        # 1. Dataset column
        course = record.get("Course")
        if course:
            c = str(course).lower()
            if "breakfast" in c: return "breakfast"
            if "snack" in c: return "snack"
            if "lunch" in c: return "lunch"
            if "dinner" in c: return "dinner"

        # 2 & 3. Keywords in name or metadata
        name = str(record.get("TranslatedRecipeName", "")).lower()
        instr = str(record.get("TranslatedInstructions", "")).lower()

        if any(k in name or k in instr for k in ["breakfast", "upma", "dosa", "idli", "poha", "paratha"]):
            return "breakfast"
        if any(k in name or k in instr for k in ["snack", "chaat", "pakora", "samosa", "tikki", "bhel"]):
            return "snack"

        # 4. Ambiguous fallback
        return "any"

    def parse(self, raw_record: dict) -> ParsedRecipe | None:
        """
        Parses raw record dictionary from Cleaned_Indian_Food_Dataset.csv
        """
        name = raw_record.get("TranslatedRecipeName")
        if not name or not str(name).strip():
            return None

        instructions = raw_record.get("TranslatedInstructions")
        if not instructions or not str(instructions).strip():
            return None

        cuisine = str(raw_record.get("Cuisine")).strip() if raw_record.get("Cuisine") else "Unknown"
        cooking_time = self._parse_float(raw_record.get("TotalTimeInMins"))

        # Handle time
        if cooking_time is not None:
            cooking_time = int(cooking_time)
            if cooking_time <= 0:
                cooking_time = None

        source_url = str(raw_record.get("URL")).strip() if raw_record.get("URL") else None
        image_url = str(raw_record.get("image-url")).strip() if raw_record.get("image-url") else None

        # Parse ingredients from Cleaned-Ingredients
        raw_ing_list = self._parse_list(raw_record.get("Cleaned-Ingredients"))

        parsed_ingredients = []
        seen_ingredients = set()
        for idx, ing_name in enumerate(raw_ing_list):
            if not ing_name or not ing_name.strip():
                continue

            cleaned_ing = self.normalizer.clean_name(ing_name)
            if cleaned_ing in seen_ingredients:
                continue
            seen_ingredients.add(cleaned_ing)

            parsed_ingredients.append(
                ParsedIngredient(
                    name=ing_name.strip(),
                    quantity=None, # CSV doesn't strictly pair clean quantities with clean names
                    unit=None,
                    preparation=None,
                    is_optional=False,
                    sort_order=idx + 1
                )
            )

        diet_type = self._infer_diet_type(raw_record, raw_ing_list)
        meal_type = self._infer_meal_type(raw_record)

        # Dataset has no nutrition data, all default to None
        return ParsedRecipe(
            name=str(name).strip(),
            instructions=str(instructions).strip(),
            cuisine=cuisine,
            meal_type=meal_type,
            cooking_time_min=cooking_time,
            servings=None,
            source_url=source_url,
            image_url=image_url,
            diet_type=diet_type,
            is_published=True,
            ingredients=parsed_ingredients,
            calories_kcal=None,
            protein_g=None,
            carbohydrates_g=None,
            fat_g=None,
            fiber_g=None,
            sodium_mg=None,
            sugar_g=None
        )
