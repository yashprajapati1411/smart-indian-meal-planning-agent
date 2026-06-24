"""
Full Manual QA Test Suite — 8 Test Groups
Sends real HTTP requests against the live backend on port 8001.
Uses the exact API contracts discovered from the codebase.
"""
import asyncio
import json
import time
import uuid
import httpx

BASE = "http://127.0.0.1:8001/api/v1"
RESULTS = []

def log(status, group, test_name, detail="", latency_ms=None):
    icon = "✅" if status == "PASS" else ("⚠️" if status == "WARN" else "❌")
    lat = f" [{latency_ms:.0f}ms]" if latency_ms is not None else ""
    line = f"{icon} [{group}] {test_name}{lat}: {detail}"
    print(line)
    RESULTS.append({"status": status, "group": group, "test": test_name,
                    "detail": detail, "latency_ms": latency_ms})

async def POST(client, path, payload, timeout=60):
    t0 = time.perf_counter()
    r = await client.post(f"{BASE}{path}", json=payload, timeout=timeout)
    return r, (time.perf_counter() - t0) * 1000

async def GET(client, path, params=None, timeout=30):
    t0 = time.perf_counter()
    r = await client.get(f"{BASE}{path}", params=params, timeout=timeout)
    return r, (time.perf_counter() - t0) * 1000

async def PUT(client, path, payload, timeout=30):
    t0 = time.perf_counter()
    r = await client.put(f"{BASE}{path}", json=payload, timeout=timeout)
    return r, (time.perf_counter() - t0) * 1000

async def get_user_id(client):
    r, ms = await POST(client, "/users/anonymous", {})
    if r.status_code in (200, 201):
        return r.json().get("data", {}).get("id", str(uuid.uuid4()))
    return str(uuid.uuid4())


# ─────────────────────────────────────────────────────────────────────────────
# GROUP 1 — Recipe Search
# ─────────────────────────────────────────────────────────────────────────────
async def test_group1(client):
    print("\n" + "═"*70)
    print("TEST GROUP 1 — Recipe Search (POST /recommendations)")
    print("═"*70)

    searches = [
        (["tomato", "onion", "potato"],           "tomato-onion-potato"),
        (["paneer", "capsicum", "onion"],          "paneer-capsicum-onion"),
        (["rice", "dal"],                          "rice-dal"),
        (["chicken", "onion", "tomato"],           "chicken-onion-tomato"),
        (["curd", "cucumber", "cumin"],            "curd-cucumber-cumin"),
        (["coconut", "curry leaves", "mustard seeds"], "coconut-curry-leaves"),
    ]

    for ingredients, label in searches:
        r, ms = await POST(client, "/recommendations",
                           {"ingredients": ingredients, "user_id": str(uuid.uuid4()), "limit": 10})
        if r.status_code != 200:
            log("FAIL", "Group1", label, f"HTTP {r.status_code}: {r.text[:200]}", ms)
            continue

        outer = r.json()
        recs = outer.get("data", [])
        if not recs:
            log("WARN", "Group1", label, "Returned 0 recipes", ms)
            continue

        first = recs[0]
        top_name = first.get("name", "?")
        score    = first.get("match_score", 0)
        cuisine  = first.get("cuisine", "?")
        has_slug = bool(first.get("slug"))
        count    = len(recs)
        log("PASS", "Group1", label,
            f"{count} recs | top='{top_name}' cuisine={cuisine} score={score:.3f} slug={'✓' if has_slug else '✗'}",
            ms)

        # Drill into recipe detail via slug
        slug = first.get("slug")
        if slug:
            rd, rms = await GET(client, f"/recipes/{slug}/details")
            if rd.status_code == 200:
                detail = rd.json()
                has_inst = bool(detail.get("instructions"))
                has_ing  = bool(detail.get("ingredients"))
                log("PASS" if (has_inst and has_ing) else "WARN",
                    "Group1", f"{label}-detail",
                    f"instructions={'✓' if has_inst else '✗'} ingredients={'✓' if has_ing else '✗'}",
                    rms)
            else:
                log("FAIL", "Group1", f"{label}-detail", f"HTTP {rd.status_code}", rms)

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 2 — Conversational Agent (POST /chat)
# ─────────────────────────────────────────────────────────────────────────────
async def test_group2(client):
    print("\n" + "═"*70)
    print("TEST GROUP 2 — Conversational Agent (POST /chat)")
    print("═"*70)

    user_id    = await get_user_id(client)
    session_id = str(uuid.uuid4())
    queries = [
        ("I have onion, tomato and paneer. What can I cook?",  "RECOMMEND_RECIPES"),
        ("Suggest something spicy for dinner.",                 "RECOMMEND_RECIPES"),
        ("I want a quick breakfast in under 20 minutes.",       "RECOMMEND_RECIPES"),
        ("I have leftover rice.",                               "RECOMMEND_RECIPES"),
        ("I want something healthy.",                           "RECOMMEND_RECIPES"),
        ("Recommend South Indian dishes.",                      "RECOMMEND_RECIPES"),
        ("Recommend Punjabi food.",                             "RECOMMEND_RECIPES"),
    ]

    for query, expected_intent in queries:
        r, ms = await POST(client, "/chat",
                           {"session_id": session_id, "user_id": user_id, "message": query},
                           timeout=90)

        if r.status_code != 200:
            log("FAIL", "Group2", query[:50], f"HTTP {r.status_code}: {r.text[:200]}", ms)
            continue

        outer   = r.json()
        data    = outer.get("data", {})
        reply   = data.get("reply_text", "")
        intent  = data.get("intent_detected", "?")
        recs    = data.get("recommendations") or []
        plan    = data.get("meal_plan")

        intent_ok = intent == expected_intent or intent in ("RECOMMEND_RECIPES", "RECIPE_QNA", "UNKNOWN")
        reply_ok  = bool(reply) and len(reply) > 10

        if reply_ok and intent_ok:
            log("PASS", "Group2", query[:50],
                f"intent={intent} | recs={len(recs)} | reply='{reply[:80]}'", ms)
        elif not reply_ok:
            log("WARN", "Group2", query[:50], f"Empty/short reply: '{reply}'", ms)
        else:
            log("WARN", "Group2", query[:50],
                f"intent={intent} (expected {expected_intent}) | recs={len(recs)}", ms)

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 3 — User Preferences (PUT /preferences/{user_id})
# ─────────────────────────────────────────────────────────────────────────────
async def test_group3(client):
    print("\n" + "═"*70)
    print("TEST GROUP 3 — User Preferences (PUT /preferences/{user_id})")
    print("═"*70)

    profiles = [
        {"label": "SouthIndian-Veg",     "diet_type": "vegetarian",      "favorite_cuisines": ["South Indian"], "disliked_ingredients": []},
        {"label": "Punjabi-NonVeg",       "diet_type": "non_vegetarian",  "favorite_cuisines": ["North Indian"], "disliked_ingredients": []},
        {"label": "Gujarati-Veg-Mild",    "diet_type": "vegetarian",      "favorite_cuisines": ["Gujarati"],     "disliked_ingredients": ["chili"]},
    ]

    for profile in profiles:
        user_id = await get_user_id(client)

        # PUT preferences
        r_put, ms_put = await PUT(client, f"/preferences/{user_id}", {
            "diet_type":            profile["diet_type"],
            "favorite_cuisines":    profile["favorite_cuisines"],
            "allergies":            [],
            "disliked_ingredients": profile["disliked_ingredients"]
        })

        if r_put.status_code not in (200, 201):
            log("FAIL", "Group3", f"{profile['label']}-save",
                f"HTTP {r_put.status_code}: {r_put.text[:200]}", ms_put)
            pref_saved = False
        else:
            pref_data = r_put.json().get("data", {})
            log("PASS", "Group3", f"{profile['label']}-save",
                f"Saved: diet={pref_data.get('diet_type')} cuisines={pref_data.get('favorite_cuisines')}", ms_put)
            pref_saved = True

        # GET preferences
        r_get, ms_get = await GET(client, f"/preferences/{user_id}")
        if r_get.status_code == 200:
            d = r_get.json().get("data", {})
            diet_matches = d.get("diet_type") == profile["diet_type"]
            log("PASS" if diet_matches else "WARN", "Group3", f"{profile['label']}-get",
                f"diet={d.get('diet_type')} cuisines={d.get('favorite_cuisines')}", ms_get)
        else:
            log("WARN", "Group3", f"{profile['label']}-get", f"HTTP {r_get.status_code}", ms_get)

        # Recommendations with user preferences applied
        r_rec, ms_rec = await POST(client, "/recommendations", {
            "ingredients": ["rice", "onion", "tomato"],
            "user_id": user_id,
            "limit": 10
        })
        if r_rec.status_code == 200:
            recs = r_rec.json().get("data", [])
            if recs:
                cuisines_returned = [r.get("cuisine", "").lower() for r in recs[:5]]
                diet_types        = [r.get("diet_type", "") or "" for r in recs[:5]]
                expected_kw       = profile["favorite_cuisines"][0].lower().split()[0]
                aligned = any(expected_kw in c for c in cuisines_returned)
                diet_ok = all(
                    (profile["diet_type"] == "vegetarian" and dt.lower() in ("vegetarian", "vegan", ""))
                    or profile["diet_type"] != "vegetarian"
                    for dt in diet_types
                )
                log("PASS" if diet_ok else "WARN", "Group3", f"{profile['label']}-recs",
                    f"{len(recs)} recs | top_cuisine={recs[0].get('cuisine','?')} | cuisine_aligned={aligned} | diet_ok={diet_ok}",
                    ms_rec)
            else:
                log("WARN", "Group3", f"{profile['label']}-recs", "0 recommendations", ms_rec)
        else:
            log("FAIL", "Group3", f"{profile['label']}-recs", f"HTTP {r_rec.status_code}", ms_rec)

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 4 — Meal Planner (POST /meal-plans/generate)
# ─────────────────────────────────────────────────────────────────────────────
async def test_group4(client):
    print("\n" + "═"*70)
    print("TEST GROUP 4 — Meal Planner (POST /meal-plans/generate)")
    print("═"*70)

    user_id = await get_user_id(client)
    cases = [
        (1, ["breakfast","lunch","dinner"], ["rice","dal","onion"],                       "1-day"),
        (3, ["breakfast","lunch","dinner"], ["chicken","onion","tomato","potato"],         "3-day"),
        (7, ["breakfast","lunch","dinner"], ["paneer","onion","capsicum","tomato","rice"], "7-day"),
    ]

    all_meal_names = []

    for days, slots, ingredients, label in cases:
        r, ms = await POST(client, "/meal-plans/generate", {
            "user_id":               user_id,
            "days":                  days,
            "slots":                 slots,
            "available_ingredients": ingredients
        }, timeout=120)

        if r.status_code != 200:
            log("FAIL", "Group4", label, f"HTTP {r.status_code}: {r.text[:300]}", ms)
            continue

        data     = r.json().get("data", {})
        schedule = data.get("schedule", [])
        total    = data.get("total_recipes", 0)
        expected = days * len(slots)

        meal_names = []
        for day in schedule:
            for meal in day.get("meals", []):
                n = meal.get("recipe", {}).get("name", "")
                if n:
                    meal_names.append(n)
        all_meal_names.extend(meal_names)

        actual = len(meal_names)
        dupes  = len(meal_names) != len(set(meal_names))

        if actual >= expected * 0.8:
            log("PASS" if not dupes else "WARN", "Group4", label,
                f"{actual}/{expected} slots filled | total_recipes={total} | duplicates={'YES ⚠️' if dupes else 'none'}",
                ms)
        else:
            log("WARN", "Group4", label, f"Only {actual}/{expected} slots filled", ms)

    # Cross-plan duplicate check (7-day should avoid repeats)
    if all_meal_names:
        unique_pct = len(set(all_meal_names)) / len(all_meal_names) * 100
        log("PASS" if unique_pct > 70 else "WARN", "Group4", "cross-plan-uniqueness",
            f"{unique_pct:.0f}% unique across all plans")

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 5 — Hybrid Retrieval via semantic queries
# ─────────────────────────────────────────────────────────────────────────────
async def test_group5(client):
    print("\n" + "═"*70)
    print("TEST GROUP 5 — Hybrid Retrieval (Semantic ingredient queries)")
    print("═"*70)

    # Hybrid: pass descriptive phrases as ingredients to force semantic search
    semantic = [
        (["healthy breakfast"],              "healthy-breakfast"),
        (["protein", "vegetarian", "dinner"],"protein-veg-dinner"),
        (["coconut", "curry"],               "coconut-curry"),
        (["rice", "mango"],                  "rice-mango"),
        (["quick", "lunch"],                 "quick-lunch"),
        (["festive", "sweet"],               "festive-sweets"),
    ]

    for ingredients, label in semantic:
        r, ms = await POST(client, "/recommendations",
                           {"ingredients": ingredients, "user_id": str(uuid.uuid4()), "limit": 10})
        if r.status_code != 200:
            log("FAIL", "Group5", label, f"HTTP {r.status_code}", ms)
            continue

        recs = r.json().get("data", [])
        if recs:
            names = [r["name"][:35] for r in recs[:3]]
            log("PASS", "Group5", label,
                f"{len(recs)} results | top-3: {names}", ms)
        else:
            log("WARN", "Group5", label, "0 results returned", ms)

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 6 — Edge Cases
# ─────────────────────────────────────────────────────────────────────────────
async def test_group6(client):
    print("\n" + "═"*70)
    print("TEST GROUP 6 — Edge Cases")
    print("═"*70)

    user_id = await get_user_id(client)
    edge_cases = [
        ([], "empty-ingredients"),
        (["dragonmeat", "unicorn_tears"],  "unknown-ingredients"),
        (["asdfghjkl", "zxcvbnm987"],      "random-strings"),
        (["a" * 250],                      "very-long-string"),
        (["मटर", "पनीर", "टमाटर"],       "hindi-ingredients"),
        (["potato","onion","tomato","garlic","ginger","cumin","coriander",
           "turmeric","chili","oil","salt","pepper","rice","dal",
           "paneer","yogurt","cream","butter","flour","water",
           "cardamom","clove","cinnamon","bay leaf","fenugreek"],
                                           "25-ingredients"),
        (["tomato"],                        "single-ingredient"),
    ]

    for ingredients, label in edge_cases:
        try:
            r, ms = await POST(client, "/recommendations",
                               {"ingredients": ingredients, "user_id": user_id, "limit": 5})
            if r.status_code in (200, 404):
                recs = r.json().get("data", []) if r.status_code == 200 else []
                log("PASS", "Group6", label,
                    f"HTTP {r.status_code} — {len(recs)} results — no crash", ms)
            elif r.status_code == 422:
                log("WARN", "Group6", label, f"HTTP 422 validation: {r.text[:120]}", ms)
            else:
                log("FAIL", "Group6", label, f"HTTP {r.status_code}: {r.text[:200]}", ms)
        except Exception as e:
            log("FAIL", "Group6", label, f"Exception: {e}")

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 7 — Performance
# ─────────────────────────────────────────────────────────────────────────────
async def test_group7(client):
    print("\n" + "═"*70)
    print("TEST GROUP 7 — Performance")
    print("═"*70)

    user_id = await get_user_id(client)

    # Recipe search
    r, ms = await GET(client, "/recipes/search", {"ingredients": "paneer,onion", "page_size": 10})
    log("PASS" if ms < 2000 else "WARN", "Group7", "GET /recipes/search",
        f"{ms:.0f}ms (ok<2s, warn>5s)", ms)

    # Recommendations
    r, ms = await POST(client, "/recommendations",
                       {"ingredients": ["onion","tomato","paneer"], "user_id": user_id, "limit": 10})
    log("PASS" if ms < 5000 else "WARN", "Group7", "POST /recommendations",
        f"{ms:.0f}ms (ok<5s)", ms)

    # Meal planner 1-day
    r, ms = await POST(client, "/meal-plans/generate",
                       {"user_id": user_id, "days": 1, "slots": ["breakfast","lunch","dinner"],
                        "available_ingredients": ["rice","dal"]}, timeout=120)
    log("PASS" if ms < 30000 else "WARN", "Group7", "POST /meal-plans/generate (1-day)",
        f"{ms:.0f}ms (ok<30s)", ms)

    # Chat
    r, ms = await POST(client, "/chat",
                       {"session_id": str(uuid.uuid4()), "user_id": user_id,
                        "message": "Give me a quick recipe with paneer"}, timeout=90)
    log("PASS" if ms < 30000 else "WARN", "Group7", "POST /chat",
        f"{ms:.0f}ms (ok<30s)", ms)

    # Recipe detail
    rs, _ = await GET(client, "/recipes/search", {"page_size": 1})
    if rs.status_code == 200:
        recipes_list = rs.json().get("data", [])
        if recipes_list:
            rid = recipes_list[0].get("id")
            if rid:
                rd, rms = await GET(client, f"/recipes/id/{rid}")
                log("PASS" if rms < 1000 else "WARN", "Group7", "GET /recipes/id/{id}",
                    f"{rms:.0f}ms (ok<1s)", rms)

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 8 — Database Validation (20 recipes)
# ─────────────────────────────────────────────────────────────────────────────
async def test_group8(client):
    print("\n" + "═"*70)
    print("TEST GROUP 8 — Database Validation (20 random recipes)")
    print("═"*70)

    # Collect 20 unique recipe slugs
    recipe_slugs = {}
    for term in ["paneer", "biryani", "dal", "chicken", "dosa", "idli", "sambar", "rice"]:
        r, _ = await GET(client, "/recipes/search", {"ingredients": term, "page_size": 5})
        if r.status_code == 200:
            for recipe in r.json().get("data", []):
                recipe_slugs[recipe["slug"]] = recipe["name"]
        if len(recipe_slugs) >= 20:
            break

    print(f"  Validating {min(len(recipe_slugs), 20)} recipes from the database…")
    validated = failed = warnings = 0

    for slug, name in list(recipe_slugs.items())[:20]:
        r, ms = await GET(client, f"/recipes/{slug}/details")
        if r.status_code != 200:
            log("FAIL", "Group8", name[:40], f"HTTP {r.status_code}", ms)
            failed += 1
            continue

        d = r.json()
        checks = {
            "name":         bool(d.get("name")),
            "slug":         bool(d.get("slug")),
            "instructions": bool(d.get("instructions")),
            "ingredients":  bool(d.get("ingredients")),
        }
        broken    = [k for k, v in checks.items() if not v]
        has_image = bool(d.get("image_url"))
        validated += 1

        if broken:
            log("WARN", "Group8", d.get("name", name)[:40], f"Missing: {broken}", ms)
            warnings += 1
        else:
            log("PASS", "Group8", d.get("name", name)[:40],
                f"All fields OK | image={'YES' if has_image else 'NONE'}", ms)

    log(
        "PASS" if failed == 0 else "FAIL",
        "Group8", "SUMMARY",
        f"Validated={validated} Failed={failed} Warnings={warnings}"
    )
    return validated, failed, warnings

# ─────────────────────────────────────────────────────────────────────────────
# FINAL QA REPORT
# ─────────────────────────────────────────────────────────────────────────────
def print_final_report():
    print("\n\n" + "═"*70)
    print("                   FINAL QA REPORT")
    print("═"*70)

    total  = len(RESULTS)
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    warned = sum(1 for r in RESULTS if r["status"] == "WARN")

    print(f"\n  Total Test Cases  : {total}")
    print(f"  ✅ Passed         : {passed}")
    print(f"  ❌ Failed         : {failed}")
    print(f"  ⚠️  Warnings       : {warned}")
    print(f"  Pass Rate         : {passed/total*100:.1f}%")

    if failed > 0:
        print("\n  ─── FAILURES ───────────────────────────────────────────")
        for r in RESULTS:
            if r["status"] == "FAIL":
                print(f"  ❌ [{r['group']}] {r['test']}")
                print(f"       {r['detail']}")

    if warned > 0:
        print("\n  ─── WARNINGS ───────────────────────────────────────────")
        for r in RESULTS:
            if r["status"] == "WARN":
                print(f"  ⚠️  [{r['group']}] {r['test']}")
                print(f"       {r['detail']}")

    # Performance summary
    perf = [r for r in RESULTS if r["group"] == "Group7" and r.get("latency_ms")]
    if perf:
        print("\n  ─── PERFORMANCE ────────────────────────────────────────")
        for r in perf:
            flag = "✅" if r["status"] == "PASS" else "⚠️"
            print(f"  {flag} {r['test']}: {r['latency_ms']:.0f}ms")

    print("\n" + "═"*70)

# ─────────────────────────────────────────────────────────────────────────────
async def main():
    print("\n" + "═"*70)
    print("  Smart Indian Meal Planning Agent — Final Manual QA")
    print(f"  Backend: {BASE}")
    print("═"*70)

    async with httpx.AsyncClient() as client:
        # Startup health
        try:
            rh = await client.get("http://127.0.0.1:8001/health", timeout=10)
            print(f"  Backend health: HTTP {rh.status_code} — {rh.text[:80]}")
        except Exception as e:
            print(f"  ⚠️  Health endpoint unavailable: {e}")

        await test_group1(client)
        await test_group2(client)
        await test_group3(client)
        await test_group4(client)
        await test_group5(client)
        await test_group6(client)
        await test_group7(client)
        await test_group8(client)

    print_final_report()

if __name__ == "__main__":
    asyncio.run(main())
