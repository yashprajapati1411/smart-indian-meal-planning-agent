# Dataset Requirements Plan
## Smart Indian Meal Planning Agent

This document outlines the datasets required to build and run the Smart Indian Meal Planning Agent platform, covering the MVP phase and future expansions.

---

## 1. Recipe Dataset

*   **Purpose:** To populate the main recipe collection, serve as the source text for vector embeddings (RAG), and provide cooking instructions to the user.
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
        "source": "manual_curation"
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
        "source": "kaggle_indian_recipes"
      }
    ]
    ```
*   **Estimated Size:** 
    *   **MVP:** 5,000 – 10,000 Indian recipes.
    *   **Production/Future:** 50,000+ recipes.
*   **Data Source:** Scraping popular Indian food blogs (e.g., Tarla Dalal, Hebbar's Kitchen, Archana's Kitchen), Kaggle Indian Food datasets, or open-source recipe APIs.
*   **Priority:** **Critical (P0)**

---

## 2. Ingredients Dataset

*   **Purpose:** To normalize user ingredient inputs (e.g., matching "potato", "aloo", and "potatoes" to the same ID) and construct relationships for cooking matches.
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
*   **Estimated Size:** 1,000 – 2,000 standard Indian pantry/kitchen ingredients.
*   **Data Source:** Curated list compiled from recipe scraping outputs; USDA FoodData Central mapped to Indian common names; manually compiled list of staples.
*   **Priority:** **Critical (P0)**

---

## 3. Recipe-Ingredients Mapping Dataset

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
*   **Estimated Size:** 40,000 – 80,000 mappings (based on an average of 8 ingredients per recipe for 5k–10k recipes).
*   **Data Source:** Extracted and parsed programmatically from the Recipe Dataset source materials using custom regex or LLM-based parsing services.
*   **Priority:** **Critical (P0)**

---

## 4. Nutrition Dataset

*   **Purpose:** To calculate macro and micronutrients for dishes at the ingredient level or directly attach aggregated nutritional calculations to recipes for goal-based recommendation (e.g., Weight Loss, High Protein).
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
*   **Estimated Size:** 5,000 – 10,000 entries (matching the recipe count).
*   **Data Source:** Indian Food Composition Tables (IFCT) by NIN (National Institute of Nutrition), nutritional calculation engines (e.g., Edamam API), or calculated programmatically using USDA / NIN database against ingredient mapping weights.
*   **Priority:** **High (P1)**

---

## 5. Ingredient Pairing Compatibility Dataset (Phase 3)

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
*   **Data Source:** Food pairing databases, recipe co-occurrence matrices (analyzing how often ingredients appear together in the scraped dataset), and manual curation of Indian culinary rules.
*   **Priority:** **Medium (P2 - Deferred to Phase 3)**
