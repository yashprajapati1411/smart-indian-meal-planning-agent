"""
Manual QA Audit - Smart Indian Meal Planning Agent
Tests all public API endpoints, recipe search, recommendations, and ranking.
"""
import requests
import sys

BASE = "http://127.0.0.1:8001"
P = []
F = []
BUGS = []


def check(label, r, expected=200, keys=None):
    ok = True
    notes = []
    if r.status_code != expected:
        ok = False
        notes.append(f"HTTP {r.status_code}")
    body = {}
    try:
        body = r.json()
    except Exception:
        ok = False
        notes.append("not JSON")
    if keys and ok:
        for k in keys:
            if k not in body:
                ok = False
                notes.append(f"missing key: {k}")
    tag = "PASS" if ok else "FAIL"
    suffix = f" => {notes}" if notes else ""
    print(f"  [{tag}] {label}{suffix}")
    (P if ok else F).append(label)
    return body if ok else {}


# ── HEALTH ─────────────────────────────────────────────────────────────────────
print("\n=== HEALTH ===")
check("GET /api/v1/health", requests.get(f"{BASE}/api/v1/health"))

# ── RECIPE SEARCH ──────────────────────────────────────────────────────────────
print("\n=== RECIPE SEARCH ===")

b = check("no filter", requests.get(f"{BASE}/api/v1/recipes/search"), keys=["data", "pagination"])
if b:
    print(f"    total returned: {len(b['data'])}")

b = check("single ingredient: paneer", requests.get(f"{BASE}/api/v1/recipes/search?ingredients=paneer"), keys=["data", "pagination"])
if b:
    print(f"    paneer results: {len(b['data'])}")

b = check("multiple ingredients: paneer,tomato,onion", requests.get(f"{BASE}/api/v1/recipes/search?ingredients=paneer,tomato,onion"), keys=["data", "pagination"])
if b:
    print(f"    multi-ingredient results: {len(b['data'])}")

b = check("diet_type=vegetarian filter", requests.get(f"{BASE}/api/v1/recipes/search?diet_type=vegetarian"), keys=["data", "pagination"])
if b:
    vr = b["data"]
    nv = [x for x in vr if x.get("diet_type") not in ("vegetarian", "vegan")]
    print(f"    vegetarian results: {len(vr)}, non-veg leaks: {len(nv)}")
    if nv:
        BUGS.append(("HIGH", "diet_type filter leak", f"{len(nv)} non-vegetarian recipes returned with diet_type=vegetarian filter"))

b = check("cuisine=Indian filter", requests.get(f"{BASE}/api/v1/recipes/search?cuisine=Indian"), keys=["data", "pagination"])
if b:
    print(f"    Indian cuisine results: {len(b['data'])}")

b = check("empty ingredients string", requests.get(f"{BASE}/api/v1/recipes/search?ingredients="), keys=["data", "pagination"])

b = check("unknown ingredient: xyzfakenonsense99", requests.get(f"{BASE}/api/v1/recipes/search?ingredients=xyzfakenonsense99"), keys=["data", "pagination"])
if b:
    print(f"    unknown_ingredient results: {len(b['data'])} (expected 0)")

b = check("no-match combo: truffle,caviar,foiegras", requests.get(f"{BASE}/api/v1/recipes/search?ingredients=truffle,caviar,foiegras"), keys=["data", "pagination"])
if b:
    print(f"    no-match results: {len(b['data'])}")

b = check("pagination: page=2, page_size=5", requests.get(f"{BASE}/api/v1/recipes/search?page=2&page_size=5"), keys=["data", "pagination"])
if b:
    pg = b["pagination"]
    pg_ok = pg.get("page") == 2 and pg.get("page_size") == 5
    print(f"    pagination meta: {pg} => correct={pg_ok}")
    if not pg_ok:
        BUGS.append(("MEDIUM", "pagination meta mismatch", f"got {pg}"))

# ── RECIPE DETAIL ──────────────────────────────────────────────────────────────
print("\n=== RECIPE DETAIL ===")

r0 = requests.get(f"{BASE}/api/v1/recipes/search?page_size=1")
slug = id_ = None
if r0.status_code == 200:
    d = r0.json().get("data", [])
    if d:
        slug = d[0].get("slug")
        id_ = d[0].get("id")

if slug:
    b = check(f"GET /recipes/{slug} (by slug)", requests.get(f"{BASE}/api/v1/recipes/{slug}"), keys=["data"])
    if b:
        rx = b["data"]
        req_fields = ["id", "name", "slug", "cuisine", "diet_type", "cooking_time_min"]
        miss = [f for f in req_fields if f not in rx]
        if miss:
            BUGS.append(("HIGH", "recipe schema", f"missing fields: {miss}"))
        else:
            print(f"    name={rx['name']} cuisine={rx['cuisine']} diet={rx['diet_type']} time={rx['cooking_time_min']}min")

    b = check(f"GET /recipes/{slug}/details", requests.get(f"{BASE}/api/v1/recipes/{slug}/details"), keys=["data"])
    if b:
        d = b["data"]
        has_ing = bool(d.get("ingredients"))
        has_ins = bool(d.get("instructions"))
        has_nut = d.get("nutrition") is not None
        print(f"    ingredients={has_ing}, instructions={has_ins}, nutrition={has_nut}")
        if not has_ing:
            BUGS.append(("MEDIUM", "recipe detail", "ingredients list empty/missing"))
        if not has_ins:
            BUGS.append(("MEDIUM", "recipe detail", "instructions missing"))

if id_:
    check(f"GET /recipes/id/{id_}", requests.get(f"{BASE}/api/v1/recipes/id/{id_}"), keys=["data"])

check("GET /recipes/nonexistent-slug (404)", requests.get(f"{BASE}/api/v1/recipes/nonexistent-xyz-abc-123"), 404)
check("GET /recipes/id/00000...0 (404)", requests.get(f"{BASE}/api/v1/recipes/id/00000000-0000-0000-0000-000000000000"), 404)

# ── RECOMMENDATIONS ────────────────────────────────────────────────────────────
print("\n=== RECOMMENDATIONS ===")

b = check("POST /recommendations (single: paneer, limit=5)", requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["paneer"], "limit": 5}), keys=["data"])
if b:
    recs = b["data"]
    print(f"    count: {len(recs)}")
    if recs:
        r0 = recs[0]
        req_fields = ["recipe_id", "name", "slug", "match_score", "ingredient_match_pct", "matching_ingredient_names", "missing_ingredient_names"]
        miss = [f for f in req_fields if f not in r0]
        if miss:
            BUGS.append(("HIGH", "recommendation schema", f"missing: {miss}"))
        else:
            print(f"    top: {r0['name']} score={r0['match_score']:.3f} match_pct={r0['ingredient_match_pct']:.1%}")
            scores = [x["match_score"] for x in recs]
            print(f"    scores: {[round(s, 3) for s in scores]}")
            if scores != sorted(scores, reverse=True):
                BUGS.append(("HIGH", "ranking order", f"scores not descending: {scores}"))
            else:
                print("    [OK] ranking is descending")

b = check("POST /recommendations (multiple: paneer,tomato,onion,rice)", requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["paneer", "tomato", "onion", "rice"], "limit": 10}), keys=["data"])
if b:
    print(f"    multi-ingredient count: {len(b['data'])}")

b = check("POST /recommendations (empty ingredients)", requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": [], "limit": 5}), keys=["data"])
if b:
    print(f"    empty ingredients count: {len(b['data'])}")

b = check("POST /recommendations (unknown ingredient)", requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["xyzfakenonsense9999"], "limit": 5}), keys=["data"])
if b:
    print(f"    unknown ingredient count: {len(b['data'])} (expected 0)")

b = check("POST /recommendations (limit=3 enforcement)", requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["rice"], "limit": 3}), keys=["data"])
if b:
    n = len(b["data"])
    print(f"    limit=3 result count: {n}")
    if n > 3:
        BUGS.append(("MEDIUM", "limit enforcement", f"returned {n} > limit 3"))

b = check("POST /recommendations (rice,lentil - metadata check)", requests.post(f"{BASE}/api/v1/recommendations", json={"ingredients": ["rice", "lentil"], "limit": 10}), keys=["data"])
if b:
    bad = [x for x in b["data"] if "matching_ingredient_names" not in x or "missing_ingredient_names" not in x]
    if bad:
        BUGS.append(("HIGH", "recommendation metadata", f"{len(bad)} recs missing match metadata fields"))
    else:
        print("    [OK] matching/missing ingredient metadata present on all recs")

b = check("POST /recommendations (invalid payload: empty body)", requests.post(f"{BASE}/api/v1/recommendations", json={}), 422)

# ── MEAL PLANS ─────────────────────────────────────────────────────────────────
print("\n=== MEAL PLANS ===")

b = check("POST /meal-plans/generate (3 days, paneer+rice)", requests.post(f"{BASE}/api/v1/meal-plans/generate", json={"days": 3, "available_ingredients": ["paneer", "rice"]}), keys=["data"])
if b:
    mp = b["data"]
    ok_days = mp.get("days") == 3
    ok_sched = "schedule" in mp
    print(f"    days={mp.get('days')}, total_recipes={mp.get('total_recipes', 0)}, schedule_present={ok_sched}")
    if not ok_days:
        BUGS.append(("MEDIUM", "meal plan days", f"days field={mp.get('days')} expected 3"))
    if not ok_sched:
        BUGS.append(("HIGH", "meal plan schedule", "schedule key missing from response"))

b = check("POST /meal-plans/generate (1 day, no ingredients)", requests.post(f"{BASE}/api/v1/meal-plans/generate", json={"days": 1}), keys=["data"])
if b:
    print(f"    1-day total_recipes: {b['data'].get('total_recipes', 0)}")

# ── SUMMARY ────────────────────────────────────────────────────────────────────
print("\n" + "=" * 60)
print(f"PASSED: {len(P)} / {len(P) + len(F)}   |   FAILED: {len(F)} / {len(P) + len(F)}")
print("=" * 60)

if F:
    print("\nFAILURES:")
    for x in F:
        print(f"  - {x}")

if BUGS:
    print(f"\nBUGS FOUND ({len(BUGS)}):")
    for sev, t, d in BUGS:
        print(f"  [{sev}] {t}: {d}")
else:
    print("\nNO BUGS FOUND")

sys.exit(0 if len(F) == 0 else 1)
