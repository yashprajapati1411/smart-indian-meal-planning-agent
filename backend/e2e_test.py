"""
End-to-end manual test suite for Smart Indian Meal Planning Agent.
Tests all public API endpoints, recipe search, recommendations, and ranking.
"""
import sys
import os
import json
import time
import requests

BASE = "http://127.0.0.1:8000"
PASS = 0
FAIL = 0
BUGS = []
RESULTS = []

def check(label, response, expected_status=200, schema_keys=None):
    global PASS, FAIL
    ok = True
    notes = []

    # Status code
    if response.status_code != expected_status:
        ok = False
        notes.append(f"Expected {expected_status}, got {response.status_code}")

    # JSON parse
    try:
        body = response.json()
    except Exception:
        ok = False
        notes.append("Response is not valid JSON")
        body = {}

    # Schema keys
    if schema_keys and ok:
        for key in schema_keys:
            if key not in body:
                ok = False
                notes.append(f"Missing key: '{key}'")

    if ok:
        PASS += 1
        RESULTS.append(f"  [PASS] {label}")
    else:
        FAIL += 1
        err = "; ".join(notes)
        RESULTS.append(f"  [FAIL] {label}: {err}")
        BUGS.append({"test": label, "detail": err, "status": response.status_code, "body": str(body)[:300]})

    return body if ok else {}


# ─── HEALTH CHECK ────────────────────────────────────────────────────────────
print("\n=== HEALTH ===")
r = requests.get(f"{BASE}/health")
check("GET /health", r, 200)

r = requests.get(f"{BASE}/api/v1/health")
check("GET /api/v1/health", r, 200)


# ─── RECIPES ─────────────────────────────────────────────────────────────────
print("\n=== RECIPES - SEARCH ===")

# 1. Search with no filters (browsing)
r = requests.get(f"{BASE}/api/v1/recipes/search")
body = check("GET /recipes/search (no filters)", r, 200, ["data", "pagination"])
if body:
    print(f"     Total returned: {len(body.get('data', []))}")

# 2. Single ingredient
r = requests.get(f"{BASE}/api/v1/recipes/search?ingredients=paneer")
body = check("GET /recipes/search?ingredients=paneer (single)", r, 200, ["data", "pagination"])
if body:
    print(f"     Paneer results: {len(body.get('data', []))}")

# 3. Multiple ingredients
r = requests.get(f"{BASE}/api/v1/recipes/search?ingredients=paneer,tomato,onion")
body = check("GET /recipes/search?ingredients=paneer,tomato,onion (multiple)", r, 200, ["data", "pagination"])
if body:
    print(f"     Multi-ingredient results: {len(body.get('data', []))}")

# 4. Meal type filtering (diet_type)
r = requests.get(f"{BASE}/api/v1/recipes/search?diet_type=vegetarian")
body = check("GET /recipes/search?diet_type=vegetarian (filter)", r, 200, ["data", "pagination"])
if body:
    recipes = body.get("data", [])
    print(f"     Vegetarian results: {len(recipes)}")
    non_veg = [x for x in recipes if x.get("diet_type") not in ("vegetarian", "vegan")]
    if non_veg:
        BUGS.append({"test": "diet_type filter", "detail": f"Filter leak: {len(non_veg)} non-vegetarian results returned", "status": 200})
        FAIL += 1
        RESULTS.append("  [FAIL] diet_type=vegetarian filter: Returned non-vegetarian recipes")
        PASS -= 1
    else:
        print("     [OK] All returned recipes are vegetarian/vegan")

# 5. Cuisine filtering
r = requests.get(f"{BASE}/api/v1/recipes/search?cuisine=Indian")
body = check("GET /recipes/search?cuisine=Indian (cuisine filter)", r, 200, ["data", "pagination"])
if body:
    print(f"     Indian cuisine results: {len(body.get('data', []))}")

# 6. Empty ingredient list (should return all)
r = requests.get(f"{BASE}/api/v1/recipes/search?ingredients=")
check("GET /recipes/search?ingredients= (empty string)", r, 200, ["data", "pagination"])

# 7. Invalid/nonsensical ingredient
r = requests.get(f"{BASE}/api/v1/recipes/search?ingredients=xyzfake12345notareal")
body = check("GET /recipes/search?ingredients=xyzfake12345 (invalid ingredient)", r, 200, ["data", "pagination"])
if body:
    print(f"     Invalid ingredient results: {len(body.get('data', []))} (expected 0 or graceful fallback)")

# 8. No matching recipes
r = requests.get(f"{BASE}/api/v1/recipes/search?ingredients=truffles,caviar,foie+gras")
body = check("GET /recipes/search (no match expected)", r, 200, ["data", "pagination"])
if body:
    print(f"     No-match results: {len(body.get('data', []))}")

# 9. Pagination
r = requests.get(f"{BASE}/api/v1/recipes/search?page=2&page_size=5")
body = check("GET /recipes/search?page=2&page_size=5 (pagination)", r, 200, ["data", "pagination"])
if body:
    pg = body.get("pagination", {})
    assert pg.get("page") == 2, f"Expected page=2, got {pg.get('page')}"
    assert pg.get("page_size") == 5, f"Expected page_size=5, got {pg.get('page_size')}"
    print(f"     Page 2 pagination correct: {pg}")


# ─── RECIPE DETAIL ────────────────────────────────────────────────────────────
print("\n=== RECIPES - DETAIL ===")

# Get first slug from search
r = requests.get(f"{BASE}/api/v1/recipes/search?page_size=1")
first_slug = None
first_id = None
if r.status_code == 200:
    data = r.json().get("data", [])
    if data:
        first_slug = data[0].get("slug")
        first_id = data[0].get("id")

if first_slug:
    r = requests.get(f"{BASE}/api/v1/recipes/{first_slug}")
    body = check(f"GET /recipes/{{slug}} ({first_slug})", r, 200, ["data"])
    if body:
        recipe = body["data"]
        required_fields = ["id", "name", "slug", "cuisine", "diet_type"]
        missing = [f for f in required_fields if f not in recipe]
        if missing:
            BUGS.append({"test": "recipe schema", "detail": f"Missing fields: {missing}"})
            FAIL += 1
            RESULTS.append(f"  [FAIL] Recipe schema missing: {missing}")
            PASS -= 1
        else:
            print(f"     Recipe: {recipe['name']} ({recipe['cuisine']}, {recipe['diet_type']})")

    r = requests.get(f"{BASE}/api/v1/recipes/{first_slug}/details")
    body = check(f"GET /recipes/{{slug}}/details ({first_slug})", r, 200, ["data"])
    if body:
        detail = body["data"]
        print(f"     Has ingredients: {bool(detail.get('ingredients'))}")
        print(f"     Has instructions: {bool(detail.get('instructions'))}")
        print(f"     Has nutrition: {detail.get('nutrition') is not None}")

if first_id:
    r = requests.get(f"{BASE}/api/v1/recipes/id/{first_id}")
    check(f"GET /recipes/id/{{uuid}} ({first_id})", r, 200, ["data"])

# 404 cases
r = requests.get(f"{BASE}/api/v1/recipes/completely-nonexistent-slug-xyz")
check("GET /recipes/{slug} (404 not found)", r, 404)

r = requests.get(f"{BASE}/api/v1/recipes/id/00000000-0000-0000-0000-000000000000")
check("GET /recipes/id/{uuid} (404 not found)", r, 404)


# ─── RECOMMENDATIONS ──────────────────────────────────────────────────────────
print("\n=== RECOMMENDATIONS ===")

# 1. Single ingredient
r = requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["paneer"], "limit": 5})
body = check("POST /recommendations (single ingredient: paneer)", r, 200, ["data"])
if body:
    recs = body.get("data", [])
    print(f"     Recommendations: {len(recs)}")
    if recs:
        rec_fields = ["recipe_id", "name", "slug", "match_score", "ingredient_match_pct"]
        missing = [f for f in rec_fields if f not in recs[0]]
        if missing:
            BUGS.append({"test": "recommendation schema", "detail": f"Missing: {missing}"})
        else:
            print(f"     Top result: {recs[0]['name']} (score={recs[0]['match_score']:.2f})")
            # Ranking correctness: match scores should be descending
            scores = [r["match_score"] for r in recs]
            if scores != sorted(scores, reverse=True):
                BUGS.append({"test": "ranking order", "detail": f"Scores not descending: {scores}"})
                FAIL += 1
                RESULTS.append("  [FAIL] Ranking: scores not in descending order")
                PASS -= 1
            else:
                print(f"     [OK] Ranking order correct: {[round(s,2) for s in scores]}")

# 2. Multiple ingredients
r = requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["paneer", "tomato", "onion"], "limit": 10})
body = check("POST /recommendations (multiple ingredients)", r, 200, ["data"])
if body:
    print(f"     Multi-ingredient recommendations: {len(body.get('data', []))}")

# 3. Empty ingredients (graceful handling)
r = requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": [], "limit": 5})
check("POST /recommendations (empty ingredients)", r, 200, ["data"])

# 4. Invalid ingredients
r = requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["xyz_fake_ingredient_9999"], "limit": 5})
body = check("POST /recommendations (invalid ingredient)", r, 200, ["data"])
if body:
    print(f"     Invalid ingredient returns {len(body.get('data', []))} (expected 0 or empty)")

# 5. Limit enforcement
r = requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["rice"], "limit": 3})
body = check("POST /recommendations (limit=3)", r, 200, ["data"])
if body:
    recs = body.get("data", [])
    if len(recs) > 3:
        BUGS.append({"test": "limit enforcement", "detail": f"Returned {len(recs)} > limit 3"})
    else:
        print(f"     Limit=3 respected, got {len(recs)} results")

# 6. Ranking metadata check
r = requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["rice", "lentil"], "limit": 10})
body = check("POST /recommendations - metadata (matching_ingredients, missing)", r, 200, ["data"])
if body:
    for rec in body.get("data", []):
        if "matching_ingredient_names" not in rec or "missing_ingredient_names" not in rec:
            BUGS.append({"test": "rec metadata", "detail": "Missing ingredient match metadata fields"})
            break
    else:
        print("     [OK] Recommendation metadata (matching/missing ingredients) present")


# ─── MEAL PLANS ───────────────────────────────────────────────────────────────
print("\n=== MEAL PLANS ===")
r = requests.post(f"{BASE}/api/v1/meal-plans/generate", json={"days": 3, "available_ingredients": ["paneer", "rice"]})
body = check("POST /meal-plans/generate (3 days)", r, 200, ["data"])
if body:
    mp = body["data"]
    assert mp.get("days") == 3, f"Expected days=3, got {mp.get('days')}"
    assert "schedule" in mp, "Missing 'schedule'"
    print(f"     Meal plan: {mp['days']} days, {mp.get('total_recipes', 0)} total recipes")

r = requests.post(f"{BASE}/api/v1/meal-plans/generate", json={"days": 1})
check("POST /meal-plans/generate (1 day, no ingredients)", r, 200, ["data"])


# ─── SUMMARY ─────────────────────────────────────────────────────────────────
print("\n" + "="*50)
print(" FINAL TEST RESULTS")
print("="*50)
for line in RESULTS:
    print(line)

print(f"\nTotal: {PASS + FAIL} tests | PASS: {PASS} | FAIL: {FAIL}")

if BUGS:
    print(f"\nBUGS FOUND ({len(BUGS)}):")
    for b in BUGS:
        print(f"  - [{b['test']}]: {b['detail']}")
else:
    print("\nNo bugs found.")

sys.exit(0 if FAIL == 0 else 1)
