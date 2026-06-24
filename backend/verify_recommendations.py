import sys
import os
import uuid
from decimal import Decimal
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

# Make sure backend/ directory is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.main import app
from app.api.deps import (
    get_db,
    get_preference_repository,
    get_recipe_search_service,
    get_ingredient_parser_service
)
from app.models.database import Recipe, RecipeIngredient, Ingredient, NutritionData, Preference
from app.services.types import NormalizedIngredient

client = TestClient(app)

# Helper to build mock recipes
def get_mock_recipes():
    recipe_id1 = uuid.uuid4()
    recipe_id2 = uuid.uuid4()

    # Recipe 1: Paneer Tikka (vegetarian, 30 min, matching paneer)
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
    r1.recipe_ingredients = [
        RecipeIngredient(ingredient=ing1, is_optional=False)
    ]

    # Recipe 2: Mushroom Risotto (vegetarian, 40 min, has mushrooms)
    r2 = Recipe(
        id=recipe_id2,
        name="Mushroom Risotto",
        slug="mushroom-risotto",
        cuisine="Italian",
        cooking_time_min=40,
        diet_type="vegetarian",
        image_url="http://example.com/risotto.jpg"
    )
    r2.nutrition = NutritionData(
        calories_kcal=Decimal("400.0"),
        protein_g=Decimal("8.0"),
        carbohydrates_g=Decimal("50.0"),
        fat_g=Decimal("12.0"),
        fiber_g=Decimal("3.0")
    )
    ing2 = Ingredient(name="Mushrooms")
    r2.recipe_ingredients = [
        RecipeIngredient(ingredient=ing2, is_optional=False)
    ]

    return [r1, r2]


# Mocks
class MockIngredientParserService:
    async def parse(self, raw_text, selected_ids, db=None):
        if not raw_text:
            return []
        tokens = [t.strip() for t in raw_text.split(",") if t.strip()]
        return [
            NormalizedIngredient(name=t, raw_input=t, id=None, slug=None)
            for t in tokens
        ]

class MockPreferenceRepository:
    def __init__(self, has_pref=True):
        self.has_pref = has_pref

    async def get_user_preferences(self, user_id):
        if not self.has_pref:
            return None
        return Preference(
            user_id=user_id,
            diet_type="vegetarian",
            favorite_cuisines=["Indian", "Italian"],
            allergies=["peanuts"],
            disliked_ingredients=["mushrooms"]
        )

class MockRecipeSearchService:
    def __init__(self, recipes_list):
        self.recipes_list = recipes_list

    async def search_by_ingredients(
        self,
        ingredients,
        preferences=None,
        skip=0,
        limit=20,
        sort_by="newest"
    ):
        if not ingredients:
            return []
        # Return mock candidates
        return self.recipes_list


def verify_endpoint_registration():
    print("Verifying endpoint registration...")
    response = client.get("/openapi.json")
    assert response.status_code == 200, "Failed to get openapi.json"
    schema = response.json()
    paths = schema.get("paths", {})
    assert "/api/v1/recommendations" in paths, "Endpoint /api/v1/recommendations not found in OpenAPI schema"
    post_op = paths["/api/v1/recommendations"]
    assert "post" in post_op, "POST method not found for /api/v1/recommendations"
    print("[OK] Endpoint registered correctly in OpenAPI schema.")


def verify_request_validation():
    print("Verifying request validation...")
    # Missing ingredients field
    response = client.post("/api/v1/recommendations", json={"limit": 10})
    assert response.status_code == 422, f"Expected 422 for invalid request, got {response.status_code}"

    # Invalid user_id format
    response = client.post("/api/v1/recommendations", json={"user_id": "not-a-uuid", "ingredients": ["paneer"]})
    assert response.status_code == 422, f"Expected 422 for invalid UUID, got {response.status_code}"

    # Valid request structure
    app.dependency_overrides.clear()
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParserService()
    app.dependency_overrides[get_preference_repository] = lambda: MockPreferenceRepository(has_pref=True)
    app.dependency_overrides[get_recipe_search_service] = lambda: MockRecipeSearchService(get_mock_recipes())

    response = client.post("/api/v1/recommendations", json={"ingredients": ["paneer"]})
    assert response.status_code == 200, f"Expected 200 for valid request, got {response.status_code}: {response.text}"
    print("[OK] RecommendationRequest validation works perfectly.")


def verify_response_validation():
    print("Verifying response validation...")
    app.dependency_overrides.clear()
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParserService()
    app.dependency_overrides[get_preference_repository] = lambda: MockPreferenceRepository(has_pref=True)
    app.dependency_overrides[get_recipe_search_service] = lambda: MockRecipeSearchService(get_mock_recipes())

    response = client.post("/api/v1/recommendations", json={"ingredients": ["paneer"], "limit": 20})
    assert response.status_code == 200
    json_data = response.json()

    assert "data" in json_data, "Response lacks 'data' wrapper"
    data = json_data["data"]
    assert isinstance(data, list), "Response data is not a list"
    assert len(data) > 0, "No recommendations returned"

    rec = data[0]
    expected_fields = [
        "recipe_id", "name", "slug", "cuisine", "match_score",
        "ingredient_match_pct", "matching_ingredient_names",
        "missing_ingredient_names", "diet_type", "cooking_time_min",
        "image_url", "nutrition_summary"
    ]
    for field in expected_fields:
        assert field in rec, f"Field '{field}' missing from response object: {rec}"

    nut = rec["nutrition_summary"]
    assert nut is not None, "nutrition_summary is None but was mock populated"
    expected_nut_fields = [
        "calories_kcal", "protein_g", "carbohydrates_g", "fat_g", "fiber_g"
    ]
    for field in expected_nut_fields:
        assert field in nut, f"Nutrition field '{field}' missing from nutrition summary: {nut}"

    print("[OK] RecommendationResponse validation works perfectly.")


def verify_anonymous_flow():
    print("Verifying anonymous recommendation flow...")
    app.dependency_overrides.clear()
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParserService()
    app.dependency_overrides[get_preference_repository] = lambda: MockPreferenceRepository(has_pref=True)
    app.dependency_overrides[get_recipe_search_service] = lambda: MockRecipeSearchService(get_mock_recipes())

    # Send request with user_id = None
    response = client.post("/api/v1/recommendations", json={"user_id": None, "ingredients": ["paneer", "mushrooms"]})
    assert response.status_code == 200
    data = response.json()["data"]

    # Since anonymous, no allergies/disliked filters are applied. Both Paneer Tikka and Mushroom Risotto should return.
    assert len(data) == 2, f"Expected 2 recipes, got {len(data)}"
    names = {r["name"] for r in data}
    assert "Paneer Tikka" in names and "Mushroom Risotto" in names, f"Recipes missing: {names}"
    print("[OK] Anonymous recommendation flow works perfectly.")


def verify_personalized_flow():
    print("Verifying personalized recommendation flow...")
    app.dependency_overrides.clear()
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParserService()
    # Mock preferences will contain disliked_ingredients = ["mushrooms"]
    app.dependency_overrides[get_preference_repository] = lambda: MockPreferenceRepository(has_pref=True)
    app.dependency_overrides[get_recipe_search_service] = lambda: MockRecipeSearchService(get_mock_recipes())

    user_id = str(uuid.uuid4())
    # User dislikes mushrooms, so Mushroom Risotto should be filtered out
    response = client.post("/api/v1/recommendations", json={"user_id": user_id, "ingredients": ["paneer", "mushrooms"]})
    assert response.status_code == 200
    data = response.json()["data"]

    assert len(data) == 1, f"Expected 1 recipe after personalized filtering, got {len(data)}"
    assert data[0]["name"] == "Paneer Tikka", f"Expected Paneer Tikka, got {data[0]['name']}"
    print("[OK] Personalized recommendation flow works perfectly (disliked filter applied).")


def verify_ranking_order():
    print("Verifying ranking order is preserved...")
    app.dependency_overrides.clear()
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParserService()
    app.dependency_overrides[get_preference_repository] = lambda: MockPreferenceRepository(has_pref=True)

    # We want a mock search service that returns both recipes.
    # Paneer Tikka matches "paneer" (100% match, shorter cook time = higher score)
    # Mushroom Risotto does not match "paneer" (0% match, longer cook time = lower score)
    app.dependency_overrides[get_recipe_search_service] = lambda: MockRecipeSearchService(get_mock_recipes())

    response = client.post("/api/v1/recommendations", json={"user_id": None, "ingredients": ["paneer"]})
    assert response.status_code == 200
    data = response.json()["data"]

    assert len(data) == 2, f"Expected 2 recipes, got {len(data)}"
    # Paneer Tikka should be first because it matches the ingredients
    assert data[0]["name"] == "Paneer Tikka"
    assert data[1]["name"] == "Mushroom Risotto"

    # Check that scores are descending
    assert data[0]["match_score"] >= data[1]["match_score"], f"Scores not descending: {data[0]['match_score']} < {data[1]['match_score']}"
    print("[OK] Ranking order is correctly preserved and descending.")


def verify_empty_ingredients():
    print("Verifying empty ingredient list handling...")
    app.dependency_overrides.clear()
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParserService()
    app.dependency_overrides[get_preference_repository] = lambda: MockPreferenceRepository(has_pref=True)
    app.dependency_overrides[get_recipe_search_service] = lambda: MockRecipeSearchService(get_mock_recipes())

    response = client.post("/api/v1/recommendations", json={"ingredients": []})
    assert response.status_code == 200
    data = response.json()["data"]

    # Empty ingredient list should return no candidate recipes from the search service
    assert len(data) == 0, f"Expected 0 recipes for empty ingredients, got {len(data)}"
    print("[OK] Empty ingredient list handled correctly.")


def verify_preferences_none():
    print("Verifying preferences=None handling...")
    app.dependency_overrides.clear()
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParserService()
    # Mock preference repo returns None for preferences
    app.dependency_overrides[get_preference_repository] = lambda: MockPreferenceRepository(has_pref=False)
    app.dependency_overrides[get_recipe_search_service] = lambda: MockRecipeSearchService(get_mock_recipes())

    user_id = str(uuid.uuid4())
    # Even with user_id supplied, preferences are None. Both recipes should return (no disliked filtering)
    response = client.post("/api/v1/recommendations", json={"user_id": user_id, "ingredients": ["paneer", "mushrooms"]})
    assert response.status_code == 200
    data = response.json()["data"]

    assert len(data) == 2, f"Expected 2 recipes when preferences are None, got {len(data)}"
    print("[OK] Preferences=None handled correctly.")

def verify_real_dependency_graph():
    print("Verifying real dependency graph...")
    app.dependency_overrides.clear()

    # Generate mock recipes once to maintain consistent UUIDs across candidate search and detailed fetch
    mock_recipes_data = get_mock_recipes()

    # Create the mock DB session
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

    mock_db = AsyncMock()

    async def mock_execute(statement, *args, **kwargs):
        stmt_str = str(statement).lower()
        if "from recipes" in stmt_str or "update recipes" in stmt_str:
            return MockResult(mock_recipes_data)
        elif "from ingredients" in stmt_str:
            return MockResult([Ingredient(id=uuid.uuid4(), name="Paneer", slug="paneer")])
        elif "from preferences" in stmt_str:
            return MockResult([Preference(
                user_id=uuid.uuid4(),
                diet_type="vegetarian",
                favorite_cuisines=["Indian"],
                allergies=["peanuts"],
                disliked_ingredients=[]
            )])
        return MockResult([])

    mock_db.execute = mock_execute

    from app.repositories.recipe import RecipeRepository
    from app.repositories.ingredient import IngredientRepository
    from app.repositories.preference import PreferenceRepository
    from app.api.deps import get_recipe_repository, get_ingredient_repository, get_preference_repository

    app.dependency_overrides[get_recipe_repository] = lambda: RecipeRepository(mock_db)
    app.dependency_overrides[get_ingredient_repository] = lambda: IngredientRepository(mock_db)
    app.dependency_overrides[get_preference_repository] = lambda: PreferenceRepository(mock_db)

    # Send request to the recommendations endpoint
    response = client.post("/api/v1/recommendations", json={"ingredients": ["paneer"], "limit": 5})
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    json_data = response.json()
    assert "data" in json_data, "Response lacks 'data' wrapper"
    data = json_data["data"]
    if len(data) == 0:
        print("DEBUG JSON DATA:", json_data)
    assert len(data) > 0, "No recommendations returned through real dependency graph"
    print(f"[OK] Real dependency graph executed successfully. Returned {len(data)} recommendations.")


if __name__ == "__main__":
    try:
        verify_endpoint_registration()
        verify_request_validation()
        verify_response_validation()
        verify_anonymous_flow()
        verify_personalized_flow()
        verify_ranking_order()
        verify_empty_ingredients()
        verify_preferences_none()
        verify_real_dependency_graph()
        print("\nAll Phase 6 API verifications PASSED successfully.")
        sys.exit(0)
    except AssertionError as e:
        print(f"\n[ERROR] Verification failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Unexpected exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
