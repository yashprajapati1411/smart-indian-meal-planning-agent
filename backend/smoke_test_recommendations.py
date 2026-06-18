import sys
import os
import uuid
from decimal import Decimal
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

# Make sure backend/ directory is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.main import app
from app.api.deps import get_recipe_repository, get_ingredient_repository, get_preference_repository
from app.repositories.recipe import RecipeRepository
from app.repositories.ingredient import IngredientRepository
from app.repositories.preference import PreferenceRepository
from app.models.database import Recipe, RecipeIngredient, Ingredient, NutritionData, Preference

# --- Mock Database Setup ---
def get_mock_recipes():
    recipe_id1 = uuid.uuid4()
    r1 = Recipe(
        id=recipe_id1,
        name="Paneer Tikka",
        slug="paneer-tikka",
        cuisine="Indian",
        cooking_time_min=30,
        diet_type="vegetarian",
        image_url="http://example.com/paneer.jpg"
    )
    r1.nutrition = NutritionData(
        calories_kcal=Decimal("300.0"),
        protein_g=Decimal("15.0"),
        carbohydrates_g=Decimal("10.0"),
        fat_g=Decimal("20.0"),
        fiber_g=Decimal("2.0")
    )
    ing1 = Ingredient(name="Paneer")
    r1.recipe_ingredients = [RecipeIngredient(ingredient=ing1, is_optional=False)]
    return [r1]

class MockScalarResult:
    def __init__(self, items): self.items = items
    def all(self): return self.items
    def first(self): return self.items[0] if self.items else None

class MockResult:
    def __init__(self, items): self.items = items
    def scalars(self): return MockScalarResult(self.items)

mock_db = AsyncMock()

async def mock_execute(statement, *args, **kwargs):
    stmt_str = str(statement).lower()
    if "from ingredients" in stmt_str or "join ingredients" in stmt_str:
        return MockResult([Ingredient(id=uuid.uuid4(), name="Paneer", slug="paneer")])
    elif "from preferences" in stmt_str:
        return MockResult([Preference(
            user_id=uuid.uuid4(),
            diet_type="vegetarian",
            favorite_cuisines=["Indian"],
            allergies=[],
            disliked_ingredients=[]
        )])
    elif "from recipes" in stmt_str:
        return MockResult(get_mock_recipes())
    return MockResult([])

mock_db.execute = mock_execute

# Apply dependency overrides to bypass real DB connection
app.dependency_overrides[get_recipe_repository] = lambda: RecipeRepository(mock_db)
app.dependency_overrides[get_ingredient_repository] = lambda: IngredientRepository(mock_db)
app.dependency_overrides[get_preference_repository] = lambda: PreferenceRepository(mock_db)

# Initialize TestClient
client = TestClient(app)

def run_tests():
    print("=====================================================")
    print("   Starting Smoke Tests for Recommendation API")
    print("=====================================================\n")
    
    # 1. POST /api/v1/recommendations with valid ingredients
    req1 = {"ingredients": ["paneer", "tomato"], "limit": 5}
    print("--- Test 1: Valid ingredients ---")
    print(f"Request: POST /api/v1/recommendations\nPayload: {req1}")
    res1 = client.post("/api/v1/recommendations", json=req1)
    print(f"Status: {res1.status_code}")
    print(f"Response Payload: {res1.json()}\n")
    assert res1.status_code == 200, "Expected status 200 for valid ingredients"
    assert "data" in res1.json(), "Expected 'data' key in response"

    # 2. POST /api/v1/recommendations with empty ingredients
    req2 = {"ingredients": []}
    print("--- Test 2: Empty ingredients ---")
    print(f"Request: POST /api/v1/recommendations\nPayload: {req2}")
    res2 = client.post("/api/v1/recommendations", json=req2)
    print(f"Status: {res2.status_code}")
    print(f"Response Payload: {res2.json()}\n")
    assert res2.status_code == 200, "Expected status 200 for empty ingredients"
    assert "data" in res2.json(), "Expected 'data' key in response"

    # 3. POST /api/v1/recommendations with invalid UUID
    req3 = {"user_id": "invalid-uuid-string", "ingredients": ["paneer"]}
    print("--- Test 3: Invalid UUID ---")
    print(f"Request: POST /api/v1/recommendations\nPayload: {req3}")
    res3 = client.post("/api/v1/recommendations", json=req3)
    print(f"Status: {res3.status_code}")
    print(f"Response Payload: {res3.json()}\n")
    assert res3.status_code == 422, "Expected status 422 for invalid UUID"

    # 4. POST /api/v1/recommendations with non-existent user_id
    fake_uuid = str(uuid.uuid4())
    req4 = {"user_id": fake_uuid, "ingredients": ["chicken"]}
    print(f"--- Test 4: Non-existent user_id ({fake_uuid}) ---")
    print(f"Request: POST /api/v1/recommendations\nPayload: {req4}")
    res4 = client.post("/api/v1/recommendations", json=req4)
    print(f"Status: {res4.status_code}")
    print(f"Response Payload: {res4.json()}\n")
    assert res4.status_code == 200, "Expected status 200 for non-existent user_id"
    assert "data" in res4.json(), "Expected 'data' key in response"

    print("=====================================================")
    print("         All smoke tests PASSED successfully!        ")
    print("=====================================================")

if __name__ == "__main__":
    try:
        run_tests()
    except AssertionError as e:
        print(f"Smoke Test Failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
