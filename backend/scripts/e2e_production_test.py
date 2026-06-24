import os
import sys
import time
import requests
import json

BASE_URL = "http://127.0.0.1:8001/api/v1"

def print_header(title):
    print(f"\n{'='*60}")
    print(f" {title}")
    print(f"{'='*60}")

def measure_time(func):
    def wrapper(*args, **kwargs):
        start = time.time()
        res = func(*args, **kwargs)
        duration = time.time() - start
        if duration > 2.0:
            print(f"  [WARNING] High latency: {duration:.2f}s")
        else:
            print(f"  [Latency: {duration:.2f}s]")
        return res
    return wrapper

@measure_time
def test_search_recipes():
    print("Testing /recipes/search (no query)")
    res = requests.get(f"{BASE_URL}/recipes/search", params={"limit": 10})
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    json_data = res.json()
    data = json_data.get("data", [])
    assert len(data) > 0, "Expected recipes, got empty list"
    assert "id" in data[0], "Recipe missing 'id'"
    print(f"  Passed! Found {len(data)} recipes.")
    return data[0]["id"], data[0]["slug"]

@measure_time
def test_search_by_ingredient():
    print("Testing /recipes/search?ingredients=tomato,onion")
    res = requests.get(f"{BASE_URL}/recipes/search", params={"ingredients": "tomato,onion", "limit": 5})
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    json_data = res.json()
    data = json_data.get("data", [])
    if len(data) == 0:
        print(f"DEBUG: {json_data}")
    assert len(data) > 0, "Expected recipes, got empty list"
    print(f"  Passed! Found {len(data)} recipes for tomato and onion.")

@measure_time
def test_get_recipe_by_id(recipe_id):
    print(f"Testing /recipes/id/{{id}} for {recipe_id}")
    res = requests.get(f"{BASE_URL}/recipes/id/{recipe_id}")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    json_data = res.json()
    data = json_data.get("data", {})
    assert data["id"] == recipe_id, "Recipe ID mismatch"
    print(f"  Passed! Found recipe: {data['name']}")

@measure_time
def test_get_recipe_by_slug(slug):
    print(f"Testing /recipes/{{slug}}/details for {slug}")
    res = requests.get(f"{BASE_URL}/recipes/{slug}/details")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    json_data = res.json()
    data = json_data.get("data", {})
    assert data["slug"] == slug, "Recipe slug mismatch"
    assert "ingredients" in data, "Missing ingredients array"
    print(f"  Passed! Found recipe details: {data['name']}")

@measure_time
def test_recommendation_engine():
    print("Testing /recommendations/recommend")
    payload = {
        "ingredients": ["onion", "tomato"],
        "diet_type": "vegetarian",
        "meal_type": "dinner",
        "limit": 5
    }
    res = requests.post(f"{BASE_URL}/recommendations", json=payload)
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    json_data = res.json()
    data = json_data.get("data", [])
    assert len(data) > 0, "Expected recommendations"
    assert "match_score" in data[0], "Missing match_score"
    print(f"  Passed! Received {len(data)} recommendations. Top match score: {data[0]['match_score']}")

@measure_time
def test_meal_planner():
    print("Testing /meal-plans/generate (1-day plan)")
    payload = {
        "available_ingredients": ["rice", "dal", "potato"],
        "days": 1,
        "slots": ["lunch", "dinner"]
    }
    res = requests.post(f"{BASE_URL}/meal-plans/generate", json=payload)
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    json_data = res.json()
    data = json_data.get("data", {})
    assert "schedule" in data, "Missing schedule"
    assert len(data["schedule"]) > 0, "Schedule is empty"
    day1 = data["schedule"][0]
    assert day1["day"] == 1, "Missing Day 1"
    assert len(day1["meals"]) > 0, "No meals in Day 1"
    print(f"  Passed! Received 1-day meal plan. First meal: {day1['meals'][0]['recipe']['name']}")

@measure_time
def test_conversational_api():
    print("Testing /chat (Agentic RAG)")
    payload = {
        "message": "I only have paneer and capsicum. Suggest something for dinner.",
        "preferences": {
            "diet_type": "vegetarian"
        }
    }
    res = requests.post(f"{BASE_URL}/chat", json=payload)
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    json_data = res.json()
    data = json_data.get("data", {})
    assert "reply_text" in data, "Missing reply_text"
    assert "recommendations" in data, "Missing recommendations list in context"
    print(f"  Passed! Agent response length: {len(data['reply_text'])}")
    print(f"  Agent context recipes count: {len(data.get('recommendations', []))}")
    if data.get('recommendations'):
        print(f"  Top recommended recipe: {data['recommendations'][0].get('recipe', {}).get('name')}")

@measure_time
def test_edge_cases():
    print("Testing edge cases...")
    # Empty ingredient list
    res = requests.post(f"{BASE_URL}/recommendations", json={"ingredients": []})
    assert res.status_code == 200, "Empty ingredients should return 200"

    # Unknown ingredients
    res = requests.post(f"{BASE_URL}/recommendations", json={"ingredients": ["dragonmeat", "unicorn_tears"]})
    assert res.status_code == 200, "Unknown ingredients should return 200 gracefully"

    # Invalid Recipe ID
    res = requests.get(f"{BASE_URL}/recipes/00000000-0000-0000-0000-000000000000")
    assert res.status_code == 404, f"Invalid ID should return 404, got {res.status_code}"

    # Invalid Slug
    res = requests.get(f"{BASE_URL}/recipes/by-slug/invalid-slug-1234")
    assert res.status_code == 404, f"Invalid slug should return 404, got {res.status_code}"
    print("  Passed! Edge cases handled gracefully.")

def main():
    try:
        print_header("Production E2E Validation")

        print("\n--- Recipe APIs ---")
        recipe_id, slug = test_search_recipes()
        test_search_by_ingredient()
        test_get_recipe_by_id(recipe_id)
        test_get_recipe_by_slug(slug)

        print("\n--- Recommendation Engine ---")
        test_recommendation_engine()

        print("\n--- Meal Planner ---")
        test_meal_planner()

        print("\n--- Conversational API ---")
        test_conversational_api()

        print("\n--- Edge Cases ---")
        test_edge_cases()

        print_header("ALL E2E TESTS PASSED SUCCESSFULLY!")

    except AssertionError as e:
        print(f"\n[ERROR] TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n[CRITICAL] Unexpected Exception: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
