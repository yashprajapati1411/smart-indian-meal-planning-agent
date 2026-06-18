from __future__ import annotations
from app.models.database import Recipe

class ShoppingListService:
    """
    Service for aggregating ingredients from a list of recipes into a consolidated shopping list.
    """

    def build_shopping_list(self, recipes: list[Recipe]) -> list[dict]:
        """
        Consolidates ingredients from a list of recipes.
        - Excludes optional ingredients.
        - Deduplicates by ingredient name.
        - Sums quantities only when units match exactly.
        - Formats the consolidated list as ShoppingListItem dictionaries.
        """
        ingredients_map = {}

        for recipe in recipes:
            for ri in recipe.recipe_ingredients:
                if ri.is_optional:
                    continue
                if not ri.ingredient or not ri.ingredient.name:
                    continue

                name = ri.ingredient.name
                name_key = name.lower().strip()

                qty = float(ri.quantity) if ri.quantity is not None else None
                unit = ri.unit.value if (ri.unit and hasattr(ri.unit, "value")) else ri.unit
                unit_key = unit.lower().strip() if unit else ""

                if name_key not in ingredients_map:
                    ingredients_map[name_key] = {
                        "display_name": name,
                        "units": {}
                    }

                units_dict = ingredients_map[name_key]["units"]
                if unit_key not in units_dict:
                    units_dict[unit_key] = {
                        "qty": qty,
                        "display_unit": unit or ""
                    }
                else:
                    current_qty = units_dict[unit_key]["qty"]
                    if current_qty is not None and qty is not None:
                        units_dict[unit_key]["qty"] = current_qty + qty
                    elif qty is not None:
                        units_dict[unit_key]["qty"] = qty

        shopping_list = []
        for name_key, data in sorted(ingredients_map.items()):
            display_name = data["display_name"]
            amounts = []
            for unit_key, unit_data in data["units"].items():
                qty = unit_data["qty"]
                disp_unit = unit_data["display_unit"]

                if qty is not None:
                    # Clean float formatting (removes trailing decimal zeros if they represent integers)
                    qty_str = f"{int(qty)}" if qty == int(qty) else f"{qty:.3f}".rstrip('0').rstrip('.')
                    if disp_unit:
                        amounts.append(f"{qty_str} {disp_unit}")
                    else:
                        amounts.append(qty_str)
                else:
                    if disp_unit:
                        amounts.append(disp_unit)
                    else:
                        amounts.append("as needed")

            shopping_list.append({
                "ingredient_name": display_name,
                "amounts": amounts
            })

        return shopping_list
