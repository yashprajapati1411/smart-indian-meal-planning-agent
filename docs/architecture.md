# System Architecture Document (v2)
## Smart Indian Meal Planning Agent

This document outlines the high-level architecture, databases, AI agents, APIs, roadmap, and folder structure for the Smart Indian Meal Planning Agent project, based on the requirements defined in `PROJECT.md`.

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
    *   **RAG Pipeline:** Integrates Vector Search with LLM generation to ground recommendations in real recipes.
    *   **Recommendation Engine:** Ranks recipes using heuristic-based ranking utilizing user preferences and health goals.
*   **Data Layer:**
    *   **Relational Database (PostgreSQL):** Stores structured data (users, recipes, ingredients, preferences, saved recipes, meal plans).
    *   **Vector Database (ChromaDB):** Stores dense vector embeddings for recipes (with cuisine metadata embedded) for semantic similarity search.
    *   **Graph Database (Neo4j — Phase 3):** Maps relationships between ingredients, cuisines, and dish types. Introduced only in Phase 3 for the Ingredient Compatibility Engine.
*   **External Integrations:**
    *   **LLMs:** Gemini API / Llama Models for generation and reasoning.
    *   **Speech-to-Text:** Faster Whisper for processing voice queries.

---

## 2. Database Architecture

The system utilizes a polyglot persistence strategy to optimize for different types of data retrieval.

### A. PostgreSQL (Relational)
Handles structured, transactional data.

**User & Preference Tables:**
*   `users`: `id`, `email`, `password_hash`, `created_at`
*   `preferences`: `user_id` (FK → users), `diet_type`, `spice_level`, `allergies` (JSON), `favorite_cuisines` (JSON), `health_goals` (JSON)

**Recipe & Ingredient Tables:**
*   `recipes`: `id`, `name`, `cuisine`, `meal_type`, `cooking_time_min`, `difficulty`, `instructions` (TEXT), `servings`, `source`, `created_at`
*   `ingredients`: `id`, `name`, `category` (vegetable/spice/grain/etc.), `unit`, `calories_per_unit`, `is_common`
*   `recipe_ingredients`: `id`, `recipe_id` (FK → recipes), `ingredient_id` (FK → ingredients), `quantity`, `unit`, `is_optional`
*   `nutrition_data`: `id`, `recipe_id` (FK → recipes), `calories`, `protein_g`, `carbohydrates_g`, `fat_g`, `fiber_g`, `serving_size`

**Planning & Feedback Tables:**
*   `meal_plans`: `id`, `user_id` (FK → users), `start_date`, `end_date`, `plan_details` (JSON)
*   `grocery_lists`: `id`, `meal_plan_id` (FK → meal_plans), `items` (JSON), `status`
*   `user_feedback`: `id`, `user_id` (FK → users), `recipe_id` (FK → recipes), `interaction_type` (like/dislike/save), `timestamp`

### B. ChromaDB (Vector)
Handles semantic search and RAG retrieval.

*   `recipes_collection`: Stores recipe text embeddings. Metadata includes `recipe_id`, `ingredients`, `cuisine`, `region`, `meal_type`, `prep_time`, `diet_type`. Cuisine context is stored directly within each recipe embedding's metadata — no separate cuisines collection is needed.

### C. Neo4j (Graph — Phase 3 Only)
Introduced in Phase 3 to power the **Ingredient Compatibility Engine**.
*   **Nodes:** `Ingredient`, `Recipe`, `FlavorProfile`, `Cuisine`
*   **Edges:** `PAIRS_WELL_WITH`, `USED_IN`, `BELONGS_TO`, `CONFLICTS_WITH`

> **Note:** Neo4j is not part of the MVP or Phase 2 architecture. Ingredient compatibility in earlier phases will rely on simple heuristic rules or lookup tables.

---

## 3. Agent Architecture

### MVP (Phase 1) — Service-Based Orchestration

In the MVP, the AI logic is implemented as plain **Python service classes** called sequentially by the FastAPI route handlers. There is no agent framework dependency.

1.  **IngredientParserService:**
    *   **Input:** Raw user text about available ingredients OR a list of selected ingredient IDs from the categorized quick-select UI component.
    *   **Task:** Normalizes and resolves typed ingredients (e.g., mapping "aloo" to "potato") and combines them with selected quick-select items to create a clean, deduplicated inventory list.
2.  **RecipeSearchService:**
    *   **Input:** Parsed ingredient list.
    *   **Task:** Queries ChromaDB (RAG) to fetch top N matching recipes that maximize the use of available ingredients.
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

## 4. API Architecture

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

## 5. Development Roadmap

### Phase 1: Foundation & Core Pipeline (MVP)
*   **Goal:** 5,000 Recipe Dataset + Basic RAG + Simple Service Orchestration.
*   Setup Next.js frontend and FastAPI backend.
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

### Phase 4: Vision & Automation (Future)
*   **Goal:** Multimodal and IoT.
*   Image-Based Ingredient Detection (Upload fridge photos).
*   Mobile Application Release.
*   Multilingual support (Hindi, Gujarati, Tamil, etc.).

---

## 6. Folder Structure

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
│   ├── raw/                        # Raw recipe JSON/CSV files
│   ├── processed/                  # Cleaned data ready for embedding
│   └── scripts/                    # Python scripts for data cleaning & embedding
│
├── docs/                           # Documentation
│   ├── PROJECT.md                  # Main requirements
│   ├── architecture.md             # v1
│   └── architecture_v2.md          # This document
│
├── .gitignore
├── README.md
└── docker-compose.yml              # Local dev environment orchestration
```
