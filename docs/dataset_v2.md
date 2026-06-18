# Dataset Requirements Plan (v2 — With MVP Dataset Selection)
## Smart Indian Meal Planning Agent

This document outlines the datasets required to build and run the Smart Indian Meal Planning Agent platform, covering the MVP phase and future expansions. This version formalizes the selection of the official MVP recipe source dataset.

---

## 0. MVP Dataset Selection

### Selected Dataset

**Cleaned Indian Recipes Dataset**
*   **Source:** [https://www.kaggle.com/datasets/sooryaprakash12/cleaned-indian-recipes-dataset](https://www.kaggle.com/datasets/sooryaprakash12/cleaned-indian-recipes-dataset)
*   **Author:** sooryaprakash12 on Kaggle

### Why This Dataset Was Selected

| Criterion | Assessment |
|---|---|
| **Size** | ~5,930 recipes — directly meets the MVP target of 5,000–10,000 recipes |
| **Pre-cleaned** | Ingredients are already cleaned and normalized, significantly reducing preprocessing effort |
| **Indian focus** | Entirely Indian recipes with regional cuisine labels — aligns perfectly with project goals |
| **Structured fields** | Contains recipe names, ingredients, instructions, cuisine, and cooking time — all fields required by the database schema |
| **Source URLs** | Each recipe has an original source URL, enabling attribution and future data augmentation |
| **Image URLs** | Dish images are available for UI display without additional scraping |
| **Free to use** | Publicly available on Kaggle for non-commercial research and development |

### Dataset Statistics

| Statistic | Value |
|---|---|
| **Total Recipes** | ~5,930 |
| **Cleaned Ingredient Lists** | ✅ Yes |
| **Step-by-step Instructions** | ✅ Yes |
| **Cuisine Labels** | ✅ Yes (Indian regional cuisines) |
| **Cooking Time** | ✅ Yes |
| **Source URL per Recipe** | ✅ Yes |
| **Image URL per Recipe** | ✅ Yes |
| **Estimated `recipe_ingredients` rows** | ~47,000–60,000 (avg. 8–10 ingredients/recipe) |

### Dataset Column → Internal Database Field Mapping

| Dataset Column | Internal Field | Table | Notes |
|---|---|---|---|
| `TranslatedRecipeName` | `name` | `recipes` | Direct mapping |
| `TranslatedInstructions` | `instructions` | `recipes` | Store as full text |
| `Cuisine` | `cuisine` | `recipes` | Normalize casing (e.g., `south indian` → `South Indian`) |
| `TotalTimeInMins` | `cooking_time_min` | `recipes` | Parse integer from string if needed |
| `URL` | `source` | `recipes` | Original recipe source URL |
| `image-url` | `image_url` | `recipes` | Add this column to the recipes table |
| `Cleaned-Ingredients` | `name`, `aliases`, `category` | `ingredients` | Parse comma-separated string; match/create ingredient rows |
| `Cleaned-Ingredients` | `recipe_id`, `ingredient_id`, `quantity`, `unit` | `recipe_ingredients` | One row per ingredient per recipe; best-effort quantity/unit parse |
| `Ingredient-count` | `ingredient_count` (ChromaDB metadata) | ChromaDB | Store in embedding metadata for filtering |
| *(derived)* | `difficulty` | `recipes` | Derived from `Ingredient-count`: ≤5 → Easy, ≤10 → Medium, >10 → Hard |
| *(derived)* | `meal_type` | `recipes` | Infer from recipe name heuristics; default to `null` initially |
| *(derived)* | `servings` | `recipes` | Default to `2`; update manually or via future parsing |

---

## 1. Dataset Validation Checklist

Before importing the Kaggle dataset into PostgreSQL and ChromaDB, the following checks must be performed by the cleaning pipeline (`dataset/scripts/01_clean.py`).

### Completeness Checks
- [ ] `TranslatedRecipeName` is non-null and non-empty for all rows
- [ ] `Cleaned-Ingredients` is non-null and contains at least 1 item per row
- [ ] `TranslatedInstructions` is non-null and non-empty for all rows
- [ ] `Cuisine` is non-null (rows with null cuisine may be tagged `Unknown`)
- [ ] `TotalTimeInMins` is a positive integer (drop or flag rows with 0 or null)

### Consistency Checks
- [ ] Cuisine labels are normalized to a controlled vocabulary (title case, no duplicates across spellings)
- [ ] `Cleaned-Ingredients` strings are consistently delimited (comma-separated with no trailing commas)
- [ ] `TotalTimeInMins` is within a sane range (1–600 minutes; flag outliers above 600)
- [ ] `Ingredient-count` matches the actual parsed count from `Cleaned-Ingredients`

### Deduplication Checks
- [ ] No duplicate `TranslatedRecipeName` + `Cuisine` combinations
- [ ] No duplicate `URL` values (each source URL should map to one unique recipe)

### Quality Checks
- [ ] Instructions are in English (dataset is pre-translated; spot-check 50 rows)
- [ ] Ingredient tokens do not contain HTML artifacts or escape characters
- [ ] `image-url` values are valid HTTP(S) URLs (validate format, not live reachability)

### Post-Import Checks
- [ ] Row count in `recipes` table matches cleaned CSV row count
- [ ] Row count in `recipe_ingredients` matches expected range (~47,000–60,000)
- [ ] ChromaDB `recipes_collection` document count matches `recipes` table count
- [ ] Spot-test 10 random recipe embeddings via semantic search to confirm retrieval relevance

---

## 2. Dataset Processing Pipeline

The pipeline transforms the raw Kaggle CSV into a live, queryable system across PostgreSQL and ChromaDB. Each step corresponds to a numbered script in `dataset/scripts/`.

```
┌─────────────────────────────────────────────────────────┐
│   STEP 1: Raw Dataset                                   │
│   dataset/raw/indian_recipes.csv                        │
│   ~5,930 rows, original Kaggle CSV                      │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼  01_clean.py
┌─────────────────────────────────────────────────────────┐
│   STEP 2: Cleaning & Validation                         │
│   • Drop null/empty rows (Name, Ingredients, Instr.)   │
│   • Normalize cuisine label casing                      │
│   • Parse TotalTimeInMins to integer                    │
│   • Deduplicate by URL and RecipeName+Cuisine           │
│   • Flag/remove HTML artifacts in instructions          │
│   • Derive difficulty from Ingredient-count             │
│   Output: dataset/processed/recipes_clean.csv           │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼  02_normalize.py
┌─────────────────────────────────────────────────────────┐
│   STEP 3: Ingredient Normalization                      │
│   • Split Cleaned-Ingredients by comma delimiter        │
│   • Strip whitespace and quantity tokens from each item │
│   • Match each token against ingredients alias dict     │
│   • Create new ingredient entries if no match found     │
│   • Assign category (Vegetables/Spices/Masalas/etc.)   │
│   • Flag is_common if ingredient appears in >100 recipes│
│   Output: dataset/processed/ingredients.csv             │
│           dataset/processed/recipe_ingredients.csv      │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼  03_ingest_postgres.py
┌─────────────────────────────────────────────────────────┐
│   STEP 4: Database Import (PostgreSQL)                  │
│   • Upsert rows into recipes table                      │
│   • Upsert rows into ingredients table                  │
│   • Bulk insert recipe_ingredients rows                 │
│   • Validate row counts post-insert                     │
│   Tables populated: recipes, ingredients,               │
│                     recipe_ingredients                  │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼  04_embed_chromadb.py
┌─────────────────────────────────────────────────────────┐
│   STEP 5: ChromaDB Embedding Generation                 │
│   • For each recipe, construct embedding document:      │
│     "{Name} | Cuisine: {Cuisine} |                      │
│      Ingredients: {Ingredients} |                       │
│      Instructions: {Instructions[:300]}"                │
│   • Generate vector via Sentence-BERT or Gemini API     │
│   • Store in recipes_collection with metadata:          │
│     recipe_id, cuisine, cooking_time_min,               │
│     ingredient_count, diet_type                         │
│   Output: ChromaDB recipes_collection populated         │
│           (~5,930 vectors)                              │
└─────────────────────────────────────────────────────────┘
                         │
                         ▼  Live System
┌─────────────────────────────────────────────────────────┐
│   RAG Retrieval (Runtime)                               │
│   • User provides ingredients (typed or quick-select)   │
│   • IngredientParserService normalizes input            │
│   • Query embedded via same embedding model             │
│   • ChromaDB semantic similarity search → Top N recipes │
│   • RankingService scores and filters results           │
│   • Response returned to frontend                       │
└─────────────────────────────────────────────────────────┘
```

---

## 3. Recipe Dataset

*   **Purpose:** To populate the main recipe collection, serve as the source text for vector embeddings (RAG), and provide cooking instructions to the user. **The MVP recipe dataset is the Kaggle Cleaned Indian Recipes Dataset (~5,930 recipes).**
*   **Required Fields:**
    *   `id` (UUID or unique integer)
    *   `name` (string)
    *   `cuisine` (string: e.g., Gujarati, Punjabi, Tamil Nadu, Kerala, etc.)
    *   `meal_type` (string: e.g., Breakfast, Lunch, Dinner, Snack)
    *   `cooking_time_min` (integer)
    *   `difficulty` (string: Easy, Medium, Hard)
    *   `instructions` (string/array: Step-by-step instructions)
    *   `servings` (integer)
    *   `source` (string: URL or origin dataset identifier)
    *   `image_url` (string: URL to dish image)
*   **Example Rows:**
    ```json
    [
      {
        "id": "rec_001",
        "name": "Gujarati Kadhi",
        "cuisine": "Gujarati",
        "meal_type": "Lunch",
        "cooking_time_min": 25,
        "difficulty": "Easy",
        "instructions": [
          "Whisk sour curd and besan together in a bowl until smooth.",
          "Add water, ginger-green chili paste, turmeric, and salt; mix well.",
          "Simmer in a pan, stirring constantly to prevent curdling.",
          "In a separate small pan, heat ghee and temper with mustard seeds, cumin, fenugreek, cloves, and curry leaves.",
          "Pour tempering over the simmering kadhi. Garnish with coriander and serve hot with khichdi."
        ],
        "servings": 4,
        "source": "https://www.example.com/gujarati-kadhi",
        "image_url": "https://cdn.example.com/gujarati-kadhi.jpg"
      },
      {
        "id": "rec_002",
        "name": "Aloo Bhindi",
        "cuisine": "North Indian",
        "meal_type": "Lunch",
        "cooking_time_min": 20,
        "difficulty": "Easy",
        "instructions": [
          "Heat oil in a pan, add cumin seeds and let them splutter.",
          "Add chopped potatoes and sauté until light brown.",
          "Add chopped bhindi (okra), turmeric, chili powder, coriander powder, and salt.",
          "Cook uncovered on medium heat until tender. Serve with roti."
        ],
        "servings": 3,
        "source": "https://www.kaggle.com/datasets/sooryaprakash12/cleaned-indian-recipes-dataset",
        "image_url": "https://cdn.example.com/aloo-bhindi.jpg"
      }
    ]
    ```
*   **Estimated Size:**
    *   **MVP:** ~5,930 recipes (Kaggle dataset).
    *   **Production/Future:** 50,000+ recipes (additional scraping or datasets).
*   **Data Source:** [Kaggle — Cleaned Indian Recipes Dataset](https://www.kaggle.com/datasets/sooryaprakash12/cleaned-indian-recipes-dataset).
*   **Priority:** **Critical (P0)**

---

## 4. Ingredients Dataset

*   **Purpose:** To normalize user ingredient inputs (e.g., matching "potato", "aloo", and "potatoes" to the same ID) and construct relationships for cooking matches. The initial ingredient list is **extracted programmatically from the Kaggle dataset's `Cleaned-Ingredients` column**.
*   **Required Fields:**
    *   `id` (string/slug: e.g., `potato`)
    *   `name` (string: English name)
    *   `aliases` (array of strings: local Hindi/regional names, e.g., `["aloo", "batata", "potatoes"]`)
    *   `category` (string: e.g., `Vegetables`, `Spices`, `Masalas`, `Grains/Flours`, `Dairy`, `Lentils/Legumes`, `Oils`) — Used by the frontend to group ingredients into tabs/sections for quick selection.
    *   `is_common` (boolean: to filter if this is a kitchen staple/common item to pre-populate in the UI quick-select list)
*   **Example Rows:**
    ```json
    [
      {
        "id": "potato",
        "name": "Potato",
        "aliases": ["aloo", "batata", "potatoes"],
        "category": "Vegetables",
        "is_common": true
      },
      {
        "id": "besan",
        "name": "Gram Flour",
        "aliases": ["besan", "chana flour", "chickpea flour"],
        "category": "Grains/Flours",
        "is_common": true
      },
      {
        "id": "garam_masala",
        "name": "Garam Masala",
        "aliases": ["garam masala", "blend spices"],
        "category": "Masalas",
        "is_common": true
      },
      {
        "id": "turmeric",
        "name": "Turmeric Powder",
        "aliases": ["haldi", "turmeric"],
        "category": "Spices",
        "is_common": true
      }
    ]
    ```
*   **Estimated Size:** 1,000 – 2,000 unique ingredients (extracted from the Kaggle corpus and de-duplicated).
*   **Data Source:** Extracted automatically from the Kaggle dataset's `Cleaned-Ingredients` column via `02_normalize.py`, supplemented with a manually curated alias dictionary.
*   **Priority:** **Critical (P0)**

---

## 5. Recipe-Ingredients Mapping Dataset

*   **Purpose:** Relational mapping linking recipes to specific normalized ingredients, specifying quantities and units to run matching logic and generate shopping lists.
*   **Required Fields:**
    *   `recipe_id` (string: FK → recipes)
    *   `ingredient_id` (string: FK → ingredients)
    *   `quantity` (float)
    *   `unit` (string: e.g., grams, cups, pieces, tbsp, tsp)
    *   `is_optional` (boolean)
*   **Example Rows:**
    ```json
    [
      {
        "recipe_id": "rec_001",
        "ingredient_id": "curd",
        "quantity": 1.0,
        "unit": "cup",
        "is_optional": false
      },
      {
        "recipe_id": "rec_001",
        "ingredient_id": "besan",
        "quantity": 0.25,
        "unit": "cup",
        "is_optional": false
      },
      {
        "recipe_id": "rec_002",
        "ingredient_id": "potato",
        "quantity": 2.0,
        "unit": "pieces",
        "is_optional": false
      }
    ]
    ```
*   **Estimated Size:** ~47,000 – 60,000 mappings (based on ~8–10 ingredients per recipe across ~5,930 recipes).
*   **Data Source:** Parsed programmatically from the Kaggle dataset's `Cleaned-Ingredients` column using `02_normalize.py`. Quantity and unit values are best-effort extracted via regex; defaulted to `null` where unparseable.
*   **Priority:** **Critical (P0)**

---

## 6. Nutrition Dataset

*   **Purpose:** To calculate macro and micronutrients for dishes at the ingredient level or directly attach aggregated nutritional calculations to recipes for goal-based recommendation (e.g., Weight Loss, High Protein). **Note: The Kaggle dataset does not include nutrition data — this must be calculated separately using ingredient-level lookup tables.**
*   **Required Fields:**
    *   `recipe_id` (string: FK → recipes)
    *   `calories` (float: kcal)
    *   `protein_g` (float)
    *   `carbohydrates_g` (float)
    *   `fat_g` (float)
    *   `fiber_g` (float)
    *   `serving_size` (string: e.g., "1 bowl", "250g")
*   **Example Rows:**
    ```json
    [
      {
        "recipe_id": "rec_001",
        "calories": 180.0,
        "protein_g": 6.5,
        "carbohydrates_g": 18.0,
        "fat_g": 9.0,
        "fiber_g": 1.2,
        "serving_size": "200ml"
      },
      {
        "recipe_id": "rec_002",
        "calories": 240.0,
        "protein_g": 4.0,
        "carbohydrates_g": 28.0,
        "fat_g": 13.0,
        "fiber_g": 5.5,
        "serving_size": "150g"
      }
    ]
    ```
*   **Estimated Size:** ~5,930 entries (matching the MVP recipe count).
*   **Data Source:** Indian Food Composition Tables (IFCT) by NIN (National Institute of Nutrition), the Edamam Nutrition API, or calculated programmatically by summing per-ingredient nutrition values from the USDA FoodData Central database.
*   **Priority:** **High (P1)**

---

## 7. Ingredient Pairing Compatibility Dataset (Phase 3)

*   **Purpose:** Powers the Neo4j Ingredient Compatibility Engine. Feeds the system information on which ingredients pair well culturally/scientifically in Indian cooking and flags incompatible combinations.
*   **Required Fields:**
    *   `ingredient_a_id` (string: FK → ingredients)
    *   `ingredient_b_id` (string: FK → ingredients)
    *   `pairing_type` (string: Excellent, Good, Neutral, Poor)
    *   `region_context` (string/optional: e.g., South Indian, Bengali)
*   **Example Rows:**
    ```json
    [
      {
        "ingredient_a_id": "potato",
        "ingredient_b_id": "cauliflower",
        "pairing_type": "Excellent",
        "region_context": "Pan-India"
      },
      {
        "ingredient_a_id": "paneer",
        "ingredient_b_id": "capsicum",
        "pairing_type": "Excellent",
        "region_context": "North Indian"
      },
      {
        "ingredient_a_id": "bitter_gourd",
        "ingredient_b_id": "milk",
        "pairing_type": "Poor",
        "region_context": "General"
      }
    ]
    ```
*   **Estimated Size:** 5,000 – 10,000 pairings for common combinations.
*   **Data Source:** Co-occurrence matrices derived from the Kaggle recipe corpus (how often ingredients appear together), supplemented with food pairing databases and manual curation of Indian culinary rules.
*   **Priority:** **Medium (P2 - Deferred to Phase 3)**
