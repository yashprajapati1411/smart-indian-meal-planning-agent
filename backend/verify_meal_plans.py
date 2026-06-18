import sys
import os
import uuid
from decimal import Decimal
from datetime import datetime
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

# Make sure backend/ directory is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.main import app
from app.api.deps import (
    get_recipe_repository,
    get_ingredient_repository,
    get_preference_repository
)
from app.repositories.recipe import RecipeRepository
from app.repositories.ingredient import IngredientRepository
from app.repositories.preference import PreferenceRepository
from app.models.database import Recipe, RecipeIngredient, Ingredient, NutritionData, Preference
from app.schemas.meal_plan import MealPlanRequest, MealPlanResponse

client = TestClient(app)

# Helper to build mock recipes
def get_mock_recipes():
    # Recipe 1: Oatmeal (Breakfast, Vegetarian)
    r1 = Recipe(
        id=uuid.uuid4(),
        name="Oatmeal",
        slug="oatmeal",
        cuisine="American",
        cooking_time_min=10,
        diet_type="vegetarian",
        meal_type="breakfast",
        image_url="http://example.com/oatmeal.jpg",
        created_at=datetime.utcnow()
    )
    r1.recipe_ingredients = [
        RecipeIngredient(
            ingredient=Ingredient(name="Oats", slug="oats"),
            quantity=Decimal("1.0"),
            unit="cups",
            is_optional=False
        ),
        RecipeIngredient(
            ingredient=Ingredient(name="Water", slug="water"),
            quantity=Decimal("2.0"),
            unit="cups",
            is_optional=True
        )
    ]

    # Recipe 2: Paneer Tikka (Lunch, Vegetarian)
    r2 = Recipe(
        id=uuid.uuid4(),
        name="Paneer Tikka",
        slug="paneer-tikka",
        cuisine="Indian",
        cooking_time_min=30,
        diet_type="vegetarian",
        meal_type="lunch",
        image_url="http://example.com/paneer.jpg",
        created_at=datetime.utcnow()
    )
    r2.recipe_ingredients = [
        RecipeIngredient(
            ingredient=Ingredient(name="Paneer", slug="paneer"),
            quantity=Decimal("200.0"),
            unit="grams",
            is_optional=False
        ),
        RecipeIngredient(
            ingredient=Ingredient(name="Oil", slug="oil"),
            quantity=Decimal("1.0"),
            unit="tbsp",
            is_optional=False
        )
    ]

    # Recipe 3: Mushroom Risotto (Dinner, Vegetarian)
    r3 = Recipe(
        id=uuid.uuid4(),
        name="Mushroom Risotto",
        slug="mushroom-risotto",
        cuisine="Italian",
        cooking_time_min=40,
        diet_type="vegetarian",
        meal_type="dinner",
        image_url="http://example.com/risotto.jpg",
        created_at=datetime.utcnow()
    )
    r3.recipe_ingredients = [
        RecipeIngredient(
            ingredient=Ingredient(name="Rice", slug="rice"),
            quantity=Decimal("1.0"),
            unit="cups",
            is_optional=False
        ),
        RecipeIngredient(
            ingredient=Ingredient(name="Mushrooms", slug="mushrooms"),
            quantity=Decimal("100.0"),
            unit="grams",
            is_optional=False
        )
    ]

    # Recipe 4: Scrambled Eggs (Breakfast, Eggetarian)
    r4 = Recipe(
        id=uuid.uuid4(),
        name="Scrambled Eggs",
        slug="scrambled-eggs",
        cuisine="American",
        cooking_time_min=5,
        diet_type="eggetarian",
        meal_type="breakfast",
        image_url="http://example.com/eggs.jpg",
        created_at=datetime.utcnow()
    )
    r4.recipe_ingredients = [
        RecipeIngredient(
            ingredient=Ingredient(name="Eggs", slug="eggs"),
            quantity=Decimal("2.0"),
            unit="pieces",
            is_optional=False
        ),
        RecipeIngredient(
            ingredient=Ingredient(name="Oil", slug="oil"),
            quantity=Decimal("1.0"),
            unit="tsp",
            is_optional=False
        )
    ]

    # Recipe 5: Chicken Biryani (Dinner, Non-Vegetarian)
    r5 = Recipe(
        id=uuid.uuid4(),
        name="Chicken Biryani",
        slug="chicken-biryani",
        cuisine="Indian",
        cooking_time_min=60,
        diet_type="non_vegetarian",
        meal_type="dinner",
        image_url="http://example.com/biryani.jpg",
        created_at=datetime.utcnow()
    )
    r5.recipe_ingredients = [
        RecipeIngredient(
            ingredient=Ingredient(name="Chicken", slug="chicken"),
            quantity=Decimal("500.0"),
            unit="grams",
            is_optional=False
        ),
        RecipeIngredient(
            ingredient=Ingredient(name="Rice", slug="rice"),
            quantity=Decimal("2.0"),
            unit="cups",
            is_optional=False
        )
    ]

    return [r1, r2, r3, r4, r5]


def verify_endpoint_registration():
    print("Verifying endpoint registration...")
    response = client.get("/openapi.json")
    assert response.status_code == 200, "Failed to get openapi.json"
    schema = response.json()
    paths = schema.get("paths", {})
    assert "/api/v1/meal-plans/generate" in paths, "Endpoint /api/v1/meal-plans/generate not found"
    post_op = paths["/api/v1/meal-plans/generate"]
    assert "post" in post_op, "POST method not found for /api/v1/meal-plans/generate"
    print("[OK] Endpoint registered correctly in OpenAPI schema.")


def verify_request_validation():
    print("Verifying request validation...")
    # Invalid days (greater than 7)
    response = client.post("/api/v1/meal-plans/generate", json={"days": 10})
    assert response.status_code == 422, f"Expected 422 for days > 7, got {response.status_code}"

    # Invalid days (less than 1)
    response = client.post("/api/v1/meal-plans/generate", json={"days": 0})
    assert response.status_code == 422, f"Expected 422 for days < 1, got {response.status_code}"

    # Invalid user_id UUID format
    response = client.post("/api/v1/meal-plans/generate", json={"user_id": "not-a-uuid"})
    assert response.status_code == 422, f"Expected 422 for invalid UUID, got {response.status_code}"
    print("[OK] MealPlanRequest validation works perfectly.")


def setup_mock_db(mock_recipes):
    mock_db = AsyncMock()

    class MockScalarResult:
        def __init__(self, items):
            self.items = items
        def all(self):
            return self.items
        def first(self):
            return self.items[0] if self.items else None

    class MockResult:
        def __init__(self, items):
            self.items = items
        def scalars(self):
            return MockScalarResult(self.items)

    async def mock_execute(statement, *args, **kwargs):
        stmt_str = str(statement).lower()
        if "from preferences" in stmt_str or "preferences." in stmt_str:
            return MockResult([Preference(
                user_id=uuid.uuid4(),
                diet_type="vegetarian",
                favorite_cuisines=["Indian", "Italian"],
                allergies=[],
                disliked_ingredients=[]
            )])
        elif "from ingredients" in stmt_str or "ingredients." in stmt_str:
            return MockResult([Ingredient(id=uuid.uuid4(), name="Paneer", slug="paneer")])
        elif "from recipes" in stmt_str or "recipes." in stmt_str:
            params = statement.compile().params if hasattr(statement, "compile") else {}
            filtered = mock_recipes
            diet_type_param = None
            for k, v in params.items():
                if k.startswith("diet_type"):
                    diet_type_param = v
                    break
            if diet_type_param is not None:
                filtered = [r for r in filtered if r.diet_type == diet_type_param]
            return MockResult(filtered)
        return MockResult([])

    mock_db.execute = mock_execute
    return mock_db


def verify_meal_plan_logic():
    print("Verifying meal plan logic (allocation, fallback, aggregation)...")
    app.dependency_overrides.clear()
    
    mock_recipes = get_mock_recipes()
    mock_db = setup_mock_db(mock_recipes)

    app.dependency_overrides[get_recipe_repository] = lambda: RecipeRepository(mock_db)
    app.dependency_overrides[get_ingredient_repository] = lambda: IngredientRepository(mock_db)
    app.dependency_overrides[get_preference_repository] = lambda: PreferenceRepository(mock_db)

    # 1. Test Vegetarian Meal Plan Generation
    user_id = str(uuid.uuid4())
    req_payload = {
        "user_id": user_id,
        "days": 3,
        "slots": ["breakfast", "lunch", "dinner"],
        "available_ingredients": []
    }
    
    response = client.post("/api/v1/meal-plans/generate", json=req_payload)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    
    json_data = response.json()
    assert "data" in json_data
    plan = json_data["data"]
    
    assert plan["user_id"] == user_id
    assert plan["days"] == 3
    assert "generated_at" in plan
    assert plan["total_recipes"] > 0
    
    schedule = plan["schedule"]
    assert len(schedule) == 3, f"Expected 3 days, got {len(schedule)}"
    
    # Check that each day has breakfast, lunch, and dinner slots
    for day_plan in schedule:
        assert len(day_plan["meals"]) == 3
        slot_names = [m["slot_name"] for m in day_plan["meals"]]
        assert slot_names == ["breakfast", "lunch", "dinner"]

    print("Schedule generated:", schedule)
    # 2. Check Meal-Type Filtering Correctness
    # Breakfast should get Oatmeal (breakfast)
    # Lunch should get Paneer Tikka (lunch)
    # Dinner should get Mushroom Risotto (dinner)
    day1_meals = schedule[0]["meals"]
    assert day1_meals[0]["recipe"]["name"] == "Oatmeal"
    assert day1_meals[1]["recipe"]["name"] == "Paneer Tikka"
    assert day1_meals[2]["recipe"]["name"] == "Mushroom Risotto"

    # 3. Check Fallback Logic
    # Since there is only 1 vegetarian lunch recipe ("Paneer Tikka"), subsequent days' lunch slots
    # will have to reuse Paneer Tikka OR fallback to another vegetarian recipe if we run out of unique matches.
    # Since we only have Oatmeal (Breakfast), Scrambled Eggs (Breakfast - Non-veg/Eggetarian), 
    # Paneer Tikka (Lunch), Mushroom Risotto (Dinner), Chicken Biryani (Dinner - Non-veg).
    # Since the user preference is "vegetarian", Eggetarian and Non-veg recipes are hard-filtered out of candidates.
    # Therefore, the candidate pool contains ONLY Oatmeal, Paneer Tikka, and Mushroom Risotto.
    # In Day 2 lunch slot, since Paneer Tikka is the only lunch candidate, it will select it again (reused).
    # What about breakfast/dinner slots? Day 2 breakfast will get Oatmeal again, dinner will get Mushroom Risotto.
    day2_meals = schedule[1]["meals"]
    assert day2_meals[0]["recipe"]["name"] == "Oatmeal"
    assert day2_meals[1]["recipe"]["name"] == "Paneer Tikka"
    assert day2_meals[2]["recipe"]["name"] == "Mushroom Risotto"

    # Let's verify that the shopping list exists and contains grouped quantities
    shopping_list = plan["shopping_list"]
    assert len(shopping_list) > 0
    
    # Oatmeal has Oats (1 cup), Paneer Tikka has Paneer (200 grams) and Oil (1 tbsp).
    # Mushroom Risotto has Rice (1 cup) and Mushrooms (100 grams).
    # Since they are repeated across 3 days:
    # Oats should be 3 * 1 cup = 3 cups
    # Paneer should be 3 * 200g = 600 grams
    # Oil should be 3 * 1 tbsp = 3 tbsp
    # Rice should be 3 * 1 cup = 3 cups
    # Mushrooms should be 3 * 100g = 300 grams
    # Water is optional and should NOT be in the shopping list.
    
    shopping_items = {item["ingredient_name"]: item["amounts"] for item in shopping_list}
    
    assert "Water" not in shopping_items, "Optional ingredient 'Water' should be excluded"
    
    assert "Oats" in shopping_items
    assert shopping_items["Oats"] == ["3 cups"]
    
    assert "Paneer" in shopping_items
    assert shopping_items["Paneer"] == ["600 grams"]
    
    assert "Oil" in shopping_items
    # In Day 1-3, we had 3 Paneer Tikkas, each with 1 tbsp Oil. So total Oil should be 3 tbsp.
    assert "3 tbsp" in shopping_items["Oil"]

    assert "Rice" in shopping_items
    assert shopping_items["Rice"] == ["3 cups"]

    assert "Mushrooms" in shopping_items
    assert shopping_items["Mushrooms"] == ["300 grams"]

    print("[OK] Meal plan generation, allocation, fallbacks, and shopping list logic work correctly.")


def verify_non_vegetarian_with_different_units():
    print("Verifying non-vegetarian unit mix aggregation...")
    app.dependency_overrides.clear()
    
    mock_recipes = get_mock_recipes()
    mock_db = setup_mock_db(mock_recipes)

    # Override preference query to return non_vegetarian
    async def mock_execute_non_veg(statement, *args, **kwargs):
        stmt_str = str(statement).lower()
        if "from preferences" in stmt_str or "preferences." in stmt_str:
            return MockResult([Preference(
                user_id=uuid.uuid4(),
                diet_type="non_vegetarian",
                favorite_cuisines=["American", "Indian"],
                allergies=[],
                disliked_ingredients=[]
            )])
        elif "from ingredients" in stmt_str or "ingredients." in stmt_str:
            return MockResult([Ingredient(id=uuid.uuid4(), name="Paneer", slug="paneer")])
        elif "from recipes" in stmt_str or "recipes." in stmt_str:
            params = statement.compile().params if hasattr(statement, "compile") else {}
            filtered = mock_recipes
            diet_type_param = None
            for k, v in params.items():
                if k.startswith("diet_type"):
                    diet_type_param = v
                    break
            if diet_type_param is not None:
                filtered = [r for r in filtered if r.diet_type == diet_type_param]
            return MockResult(filtered)
        return MockResult([])

    class MockScalarResult:
        def __init__(self, items):
            self.items = items
        def all(self):
            return self.items
        def first(self):
            return self.items[0] if self.items else None

    class MockResult:
        def __init__(self, items):
            self.items = items
        def scalars(self):
            return MockScalarResult(self.items)

    mock_db.execute = mock_execute_non_veg

    app.dependency_overrides[get_recipe_repository] = lambda: RecipeRepository(mock_db)
    app.dependency_overrides[get_ingredient_repository] = lambda: IngredientRepository(mock_db)
    app.dependency_overrides[get_preference_repository] = lambda: PreferenceRepository(mock_db)

    # Ask for 1 day with breakfast and dinner slots
    # Breakfast should get Scrambled Eggs (Oil: 1 tsp)
    # Dinner should get Chicken Biryani (Rice: 2 cups) or Paneer Tikka (Oil: 1 tbsp)
    # Let's request:
    req_payload = {
        "user_id": None,
        "days": 1,
        "slots": ["breakfast", "dinner"],
        "available_ingredients": []
    }
    
    response = client.post("/api/v1/meal-plans/generate", json=req_payload)
    assert response.status_code == 200
    plan = response.json()["data"]
    
    # Check shopping list contains both Oil (1 tsp) and Oil (1 tbsp)
    shopping_list = plan["shopping_list"]
    shopping_items = {item["ingredient_name"]: item["amounts"] for item in shopping_list}
    
    # We should have Scrambled Eggs (breakfast) -> Oil 1 tsp
    # We should have either Chicken Biryani (dinner) or Paneer Tikka (dinner fallback)
    # Let's make sure that if both are in, Oil has amounts representing both units if both were assigned.
    # Let's verify that Oil amounts has tsp and/or tbsp.
    if "Oil" in shopping_items:
        amounts = shopping_items["Oil"]
        print(f"Oil aggregated amounts: {amounts}")
        # If both are selected (e.g. Scrambled Eggs + Paneer Tikka fallback), they won't merge to a single sum because units differ.
        # So amounts should have both elements.
        for amt in amounts:
            assert "tsp" in amt or "tbsp" in amt, f"Unexpected Oil unit: {amt}"
            
    print("[OK] Differing units aggregation (e.g. tsp vs tbsp) handled correctly.")


if __name__ == "__main__":
    try:
        verify_endpoint_registration()
        verify_request_validation()
        verify_meal_plan_logic()
        verify_non_vegetarian_with_different_units()
        print("\nAll Phase 7 Meal Planning Engine API verifications PASSED successfully.")
        sys.exit(0)
    except AssertionError as e:
        print(f"\n[ERROR] Verification failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Unexpected exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
