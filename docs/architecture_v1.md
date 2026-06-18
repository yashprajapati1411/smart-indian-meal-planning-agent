# System Architecture Document (v1 — With MVP Dataset)
## Smart Indian Meal Planning Agent

This document outlines the high-level architecture, databases, AI agents, APIs, roadmap, and folder structure for the Smart Indian Meal Planning Agent project, based on the requirements defined in `PROJECT.md`. This version incorporates the officially selected MVP recipe dataset.

---

## 1. Complete System Architecture

The platform follows a modular, scalable client-server architecture. The MVP prioritizes simplicity with plain service-based orchestration; advanced agent workflows are introduced in Phase 2.

*   **Client Layer (Frontend):**
    *   Built with **Next.js**, **React**, and **Tailwind CSS**.
    *   Responsible for user interactions: capturing preferences, displaying meal plans, voice recording, and providing a dual-mode ingredient selection interface (manual text typing/auto-suggest + categorized quick-select grid for Vegetables, Spices, Masalas, etc.).
*   **API / Gateway Layer (Backend):**
    *   Powered by **FastAPI** (Python).
    *   Acts as the main orchestrator, handling business logic, routing requests to service modules (MVP) or AI agents (Phase 2+), and serving data to the frontend.
    *   Authentication is **optional for MVP** — the system can operate with anonymous sessions initially.
*   **AI & Logic Layer:**
    *   **MVP:** Simple **service-based orchestration** — dedicated Python service classes handle ingredient parsing, recipe retrieval, nutrition lookup, and ranking. No framework dependency.
    *   **Phase 2+:** Migrated to **LangGraph** for complex, multi-step agentic workflows.
    *   **RAG Pipeline:** Integrates Vector Search with LLM generation, grounded in the **Cleaned Indian Recipes Dataset (~5,930 recipes)**. Recipe text (name + ingredients + instructions + cuisine) is embedded and stored in ChromaDB for semantic retrieval.
    *   **Recommendation Engine:** Ranks recipes using heuristic-based ranking utilizing user preferences and health goals.
*   **Data Layer:**
    *   **Relational Database (PostgreSQL):** Stores structured data (users, recipes, ingredients, preferences, saved recipes, meal plans).
    *   **Vector Database (ChromaDB):** Stores dense vector embeddings for recipes (with cuisine metadata embedded) for semantic similarity search.
    *   **Graph Database (Neo4j — Phase 3):** Maps relationships between ingredients, cuisines, and dish types. Introduced only in Phase 3 for the Ingredient Compatibility Engine.
*   **External Integrations:**
    *   **LLMs:** Gemini API / Llama Models for generation and reasoning.
    *   **Speech-to-Text:** Faster Whisper for processing voice queries.

---

## 2. Selected MVP Dataset

*   **Name:** Cleaned Indian Recipes Dataset
*   **Source:** [Kaggle — sooryaprakash12/cleaned-indian-recipes-dataset](https://www.kaggle.com/datasets/sooryaprakash12/cleaned-indian-recipes-dataset)
*   **Size:** ~5,930 Indian recipes
*   **License:** Verify on Kaggle before production use.

### Dataset Columns

| Column | Description |
|---|---|
| `RecipeName` | Name of the dish |
| `Ingredients` | Cleaned, comma-separated ingredient list |
| `Instructions` | Step-by-step cooking instructions |
| `Cuisine` | Indian regional cuisine (e.g., Punjabi, South Indian) |
| `TotalTime` | Total cooking + prep time |
| `URL` | Original recipe source URL |
| `IngredientCount` | Total number of ingredients in the recipe |
| `image_url` | Link to dish image |

### Data Flow Pipeline

```
Kaggle Dataset (CSV)
      │
      ▼
Step 1: Data Cleaning & Validation
  • Drop rows with null RecipeName, Ingredients, Instructions
  • Normalize cuisine labels (e.g., map "south indian" → "South Indian")
  • Strip whitespace and encoding artifacts from Ingredients column
  • Filter out non-Indian or ambiguous recipes
      │
      ▼
Step 2: Ingredient Normalization
  • Parse the comma-separated Ingredients string into a list
  • Match each ingredient token against the ingredients table using alias lookup
  • Create any new ingredient entries not yet in the DB
  • Assign category (Vegetables / Spices / Masalas / Grains / Dairy / etc.)
      │
      ▼
Step 3: PostgreSQL Ingestion
  • Insert into recipes table
  • Insert parsed ingredients into ingredients table (if new)
  • Populate recipe_ingredients join table with quantity/unit where parseable
      │
      ▼
Step 4: ChromaDB Embedding
  • Construct embedding document per recipe:
      "{RecipeName} | Cuisine: {Cuisine} | Ingredients: {Ingredients} | Instructions: {Instructions[:300]}"
  • Generate vector embeddings via Sentence-BERT or Gemini embedding API
  • Store in ChromaDB recipes_collection with metadata:
      recipe_id, cuisine, cooking_time_min, diet_type, ingredient_count
      │
      ▼
Step 5: RAG Retrieval (Live System)
  • User provides ingredients (typed or quick-selected)
  • Query embedded via same embedding model
  • ChromaDB performs semantic similarity search
  • Top N recipes returned to RankingService for filtering & scoring
```

### Column Mapping to Database Tables

**→ `recipes` table:**

| Dataset Column | recipes Column | Notes |
|---|---|---|
| `RecipeName` | `name` | Direct mapping |
| `Cuisine` | `cuisine` | Normalize casing |
| `TotalTime` | `cooking_time_min` | Parse numeric value from string (e.g., "30 mins" → 30) |
| `Instructions` | `instructions` | Store full text |
| `URL` | `source` | Original recipe URL |
| `image_url` | `image_url` (add column) | Add column to recipes table for display |
| *(derived)* | `meal_type` | Infer from recipe name or cuisine heuristics; default to `null` initially |
| *(derived)* | `difficulty` | Derive from IngredientCount: ≤5 → Easy, ≤10 → Medium, >10 → Hard |
| *(derived)* | `servings` | Default to `2` unless parseable from Instructions |

**→ `ingredients` table:**

| Dataset Column | ingredients Column | Notes |
|---|---|---|
| `Ingredients` (parsed token) | `name` | Each token from the comma-separated list |
| *(lookup)* | `aliases` | Map via curated alias dictionary (e.g., "aloo" → potato) |
| *(classified)* | `category` | Classify using a keyword-based classifier (e.g., haldi → Spices) |
| *(derived)* | `is_common` | Flag if ingredient appears in >100 recipes |

**→ `recipe_ingredients` table:**

| Dataset Column | recipe_ingredients Column | Notes |
|---|---|---|
| *(parsed recipe row)* | `recipe_id` | FK from inserted recipes row |
| *(parsed ingredient token)* | `ingredient_id` | FK from matched/inserted ingredients row |
| *(parsed from token)* | `quantity` | Best-effort parse (e.g., "2 cups rice" → qty: 2, unit: cups). Default to `null` where unparseable |
| *(parsed from token)* | `unit` | See above |
| `false` (default) | `is_optional` | Default to false; can be updated manually |

---

## 3. Database Architecture

The system utilizes a polyglot persistence strategy to optimize for different types of data retrieval.

### A. PostgreSQL (Relational)
Handles structured, transactional data.

**User & Preference Tables:**
*   `users`: `id`, `email`, `password_hash`, `created_at`
*   `preferences`: `user_id` (FK → users), `diet_type`, `spice_level`, `allergies` (JSON), `favorite_cuisines` (JSON), `health_goals` (JSON)

**Recipe & Ingredient Tables:**
*   `recipes`: `id`, `name`, `cuisine`, `meal_type`, `cooking_time_min`, `difficulty`, `instructions` (TEXT), `servings`, `source`, `image_url`, `created_at`
*   `ingredients`: `id`, `name`, `category` (Vegetables/Spices/Masalas/Grains/Dairy/Lentils/Oils), `aliases` (JSON), `is_common`
*   `recipe_ingredients`: `id`, `recipe_id` (FK → recipes), `ingredient_id` (FK → ingredients), `quantity`, `unit`, `is_optional`
*   `nutrition_data`: `id`, `recipe_id` (FK → recipes), `calories`, `protein_g`, `carbohydrates_g`, `fat_g`, `fiber_g`, `serving_size`

**Planning & Feedback Tables:**
*   `meal_plans`: `id`, `user_id` (FK → users), `start_date`, `end_date`, `plan_details` (JSON)
*   `grocery_lists`: `id`, `meal_plan_id` (FK → meal_plans), `items` (JSON), `status`
*   `user_feedback`: `id`, `user_id` (FK → users), `recipe_id` (FK → recipes), `interaction_type` (like/dislike/save), `timestamp`

### B. ChromaDB (Vector)
Handles semantic search and RAG retrieval.

*   `recipes_collection`: Stores recipe text embeddings built from the Kaggle dataset. Each document is a structured text combining `RecipeName`, `Cuisine`, `Ingredients`, and truncated `Instructions`. Metadata includes `recipe_id`, `cuisine`, `cooking_time_min`, `ingredient_count`, `diet_type`. Cuisine context is stored directly within each recipe embedding's metadata — no separate cuisines collection is needed.

### C. Neo4j (Graph — Phase 3 Only)
Introduced in Phase 3 to power the **Ingredient Compatibility Engine**.
*   **Nodes:** `Ingredient`, `Recipe`, `FlavorProfile`, `Cuisine`
*   **Edges:** `PAIRS_WELL_WITH`, `USED_IN`, `BELONGS_TO`, `CONFLICTS_WITH`

> **Note:** Neo4j is not part of the MVP or Phase 2 architecture. Ingredient compatibility in earlier phases will rely on simple heuristic rules or lookup tables.

---

## 4. Agent Architecture

### MVP (Phase 1) — Service-Based Orchestration

In the MVP, the AI logic is implemented as plain **Python service classes** called sequentially by the FastAPI route handlers. There is no agent framework dependency.

1.  **IngredientParserService:**
    *   **Input:** Raw user text about available ingredients OR a list of selected ingredient IDs from the categorized quick-select UI component.
    *   **Task:** Normalizes and resolves typed ingredients (e.g., mapping "aloo" to "potato") and combines them with selected quick-select items to create a clean, deduplicated inventory list.
2.  **RecipeSearchService:**
    *   **Input:** Parsed ingredient list.
    *   **Task:** Queries ChromaDB (RAG) against the embedded Kaggle recipe corpus to fetch top N matching recipes that maximize the use of available ingredients.
3.  **RankingService:**
    *   **Input:** Retrieved recipes + user preferences (from Postgres).
    *   **Task:** Filters out allergens/dislikes. Ranks by ingredient match %, cuisine preference, and health goal alignment.
4.  **NutritionService:**
    *   **Input:** Selected recipe's ingredients & quantities.
    *   **Task:** Looks up `nutrition_data` table and calculates per-serving macros.

### Phase 2+ — LangGraph Agent Orchestration

In Phase 2, the service layer is upgraded to **LangGraph agents** for stateful, multi-step workflows.

1.  **Inventory Agent:** Parses and categorizes ingredients; handles leftovers.
2.  **Recipe Retrieval Agent:** Semantic search via ChromaDB RAG pipeline.
3.  **Preference Agent:** Ranks and filters recipes based on user profile.
4.  **Nutrition Agent:** Calculates calories, macros, validates against health goals.
5.  **Meal Planner Agent:** Generates 7-day meal plans with variety constraints.
6.  **Grocery Agent:** Computes missing ingredients and outputs a shopping list.

---

## 5. API Architecture

The **FastAPI** backend will expose RESTful endpoints.

*   **Auth & Users (Optional in MVP):**
    *   `POST /api/v1/auth/login`
    *   `POST /api/v1/auth/register`
    *   `GET /api/v1/users/profile`
    *   `PUT /api/v1/users/preferences`

    > In the MVP, these endpoints can be stubbed or skipped. The core recommendation flow works without login — preferences can be passed per-request.

*   **Core Features:**
    *   `POST /api/v1/recommend/by-ingredients` — Returns recipe suggestions based on current inventory.
    *   `POST /api/v1/recommend/by-leftovers` — Specialized endpoint for leftover utilization.
    *   `POST /api/v1/meal-plans/generate` — Triggers meal plan generation (service-based in MVP, agent-based in Phase 2).
    *   `GET /api/v1/meal-plans/{id}` — Fetches a saved meal plan.
    *   `GET /api/v1/grocery-lists/{plan_id}` — Fetches the generated shopping list.
*   **AI & Voice Integration (Phase 2):**
    *   `POST /api/v1/voice/query` — Accepts audio file, processes via Whisper, routes to appropriate agent, returns text/JSON.
*   **Feedback & Learning:**
    *   `POST /api/v1/recipes/{id}/feedback` — Submits user likes/dislikes to improve future recommendations.

---

## 6. Development Roadmap

### Phase 1: Foundation & Core Pipeline (MVP)
*   **Goal:** Use the Kaggle Cleaned Indian Recipes Dataset (~5,930 recipes) as the initial corpus + Basic RAG + Simple Service Orchestration.
*   Setup Next.js frontend and FastAPI backend.
*   Download and clean the Kaggle dataset (`dataset/raw/` → `dataset/processed/`).
*   Run ingestion pipeline: Cleaning → Normalization → PostgreSQL → ChromaDB embeddings.
*   Deploy PostgreSQL (with `recipes`, `ingredients`, `recipe_ingredients`, `nutrition_data` tables) and ChromaDB.
*   Build simple service classes: `IngredientParserService`, `RecipeSearchService`, `RankingService`, `NutritionService`.
*   Build the base RAG pipeline for Ingredient-Based Dish Recommendation (Features 1 & 3).
*   Authentication is **optional** — can be added as a sub-phase or deferred to Phase 2.

### Phase 2: Agent Orchestration & Planning
*   **Goal:** LangGraph Integration & Weekly Planning.
*   Migrate service classes to **LangGraph** agents for stateful multi-step workflows.
*   Implement the 6 core AI Agents (Inventory, Recipe Retrieval, Preference, Nutrition, Meal Planner, Grocery).
*   Build the Weekly Meal Planner and Grocery List Generator (Features 5 & 6).
*   Implement Regional Cuisine Intelligence and Healthy Recommendations (Features 2 & 4).
*   Add Voice Assistant integration using Faster Whisper (Feature 10).
*   Implement full User Authentication if not done in Phase 1.

### Phase 3: Knowledge Graphs & Advanced Intelligence
*   **Goal:** Neo4j Integration & Ecosystem Features.
*   Deploy **Neo4j** and build the Ingredient Compatibility Engine (Feature 8).
*   Implement User Feedback Learning loop (Feature 9).
*   Add Seasonal/Festival food suggestions and Smart Grocery Budgeting.
*   Scale recipe corpus toward 50,000+ recipes.

### Phase 4: Vision & Automation (Future)
*   **Goal:** Multimodal and IoT.
*   Image-Based Ingredient Detection (Upload fridge photos).
*   Mobile Application Release.
*   Multilingual support (Hindi, Gujarati, Tamil, etc.).

---

## 7. Folder Structure

```text
AI_receipe_generation/
├── backend/                        # FastAPI Backend
│   ├── app/
│   │   ├── api/                    # API Routers & Endpoints
│   │   │   ├── v1/
│   │   │   └── dependencies.py
│   │   ├── core/                   # Configuration, Security, Logging
│   │   ├── db/                     # PostgreSQL & ChromaDB Connections
│   │   ├── models/                 # SQLAlchemy ORM Models
│   │   ├── schemas/                # Pydantic Validation Schemas
│   │   ├── services/               # Service-based orchestration (MVP)
│   │   │   ├── ingredient_parser.py
│   │   │   ├── recipe_search.py
│   │   │   ├── ranking.py
│   │   │   └── nutrition.py
│   │   ├── agents/                 # LangGraph Agent Definitions (Phase 2)
│   │   │   ├── inventory.py
│   │   │   ├── recipe_retriever.py
│   │   │   ├── meal_planner.py
│   │   │   └── ...
│   │   └── rag/                    # Embedding logic & Vector DB queries
│   ├── requirements.txt
│   └── main.py                     # Application Entrypoint
│
├── frontend/                       # Next.js Frontend
│   ├── src/
│   │   ├── app/                    # App Router (Pages & Layouts)
│   │   ├── components/             # Reusable UI Components
│   │   │   ├── ui/                 # Base elements (Buttons, Inputs)
│   │   │   └── features/           # Complex blocks (RecipeCard, MealPlanner)
│   │   ├── hooks/                  # Custom React Hooks
│   │   ├── store/                  # State Management (Zustand/Redux)
│   │   ├── services/               # API Client & Fetchers
│   │   └── styles/                 # Tailwind Global CSS
│   ├── package.json
│   ├── tailwind.config.js
│   └── next.config.js
│
├── dataset/                        # Data Engineering & Processing
│   ├── raw/                        # Raw Kaggle CSV download
│   ├── processed/                  # Cleaned data ready for embedding
│   └── scripts/                    # Python ingestion pipeline scripts
│       ├── 01_clean.py             # Cleaning & validation
│       ├── 02_normalize.py         # Ingredient normalization & categorization
│       ├── 03_ingest_postgres.py   # Load into PostgreSQL
│       └── 04_embed_chromadb.py    # Generate embeddings & load ChromaDB
│
├── docs/                           # Documentation
│   ├── PROJECT.md                  # Main requirements
│   ├── architecture.md             # Original v2 architecture
│   ├── architecture_v1.md          # This document (with MVP dataset)
│   ├── architecture_v2.md          # Previous revision
│   └── dataset_plan.md             # Dataset details & field mappings
│
├── .gitignore
├── README.md
└── docker-compose.yml              # Local dev environment orchestration
```
