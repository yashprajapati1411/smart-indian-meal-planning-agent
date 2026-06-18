# Backend Architecture Design Document
## Smart Indian Meal Planning Agent

This document defines the backend software architecture for the Smart Indian Meal Planning Agent. It establishes the structural patterns, layer boundaries, data flow pipelines, and interface definitions using a robust service-repository design patterns to keep the FastAPI backend modular, clean, and maintainable.

---

## 1. FastAPI Folder Structure

The backend directory structure follows a clean layered architecture, organizing code by technical capability while isolating business logic, data persistence, and HTTP routing.

```text
backend/
├── app/
│   ├── api/                            # API Presentation Layer
│   │   ├── v1/
│   │   │   ├── endpoints/
│   │   │   │   ├── auth.py             # User signup, login, session generation
│   │   │   │   ├── users.py            # User profile & preferences management
│   │   │   │   ├── recipes.py          # Recipe recommendations & detail retrieval
│   │   │   │   ├── meal_plans.py       # Weekly planner endpoints
│   │   │   │   ├── grocery_lists.py    # Grocery list retrieval & item status
│   │   │   │   └── feedback.py         # Likes, dislikes, and recipe rating submissions
│   │   │   └── api.py                  # Direct API Router compiler (v1)
│   │   └── dependencies.py             # Common FastAPI Depends (DB session, current user)
│   │
│   ├── core/                           # System Configuration & Infrastructure
│   │   ├── config.py                   # Environment settings & global variables (pydantic-settings)
│   │   ├── security.py                 # Password hashing, JWT token creation, and validation
│   │   └── logging.py                  # Structured logging configuration
│   │
│   ├── db/                             # Data Access Configuration
│   │   ├── session.py                  # SQLAlchemy engine & sessionmaker config (PostgreSQL)
│   │   └── chroma.py                   # ChromaDB client initialization & collection access
│   │
│   ├── models/                         # SQLAlchemy ORM Models (matches database_schema_v2)
│   │   ├── database.py                 # Core ORM definitions (User, Recipe, etc.)
│   │   └── base.py                     # Declarative base class
│   │
│   ├── schemas/                        # Pydantic Data Validation Schemas
│   │   ├── auth.py                     # Token models & registration request schemas
│   │   ├── user.py                     # User profile & preference schemas
│   │   ├── recipe.py                   # Recipe response & search parameter schemas
│   │   ├── meal_plan.py                # Meal plan creation & response schemas
│   │   └── feedback.py                 # User feedback input validation
│   │
│   ├── repositories/                   # Data Access (Repository) Layer
│   │   ├── base.py                     # Generic CRUD Base Repository
│   │   ├── user.py                     # User & preferences CRUD operations
│   │   ├── recipe.py                   # Recipe & ingredient mapping queries
│   │   ├── meal_plan.py                # Meal plan & schedule CRUD operations
│   │   ├── grocery_list.py             # Grocery list compilation & item updates
│   │   └── feedback.py                 # User feedback query operations
│   │
│   ├── services/                       # Business Logic (Service) Layer
│   │   ├── ingredient_parser.py        # String cleaning, alias matching, and categorizing
│   │   ├── recipe_search.py            # ChromaDB semantic search interface & fallback logic
│   │   ├── ranking.py                  # User preference/allergy filtering & heuristic matching
│   │   ├── nutrition.py                # Recipe nutrition calculation & lookup
│   │   ├── meal_planner.py             # Weekly scheduler & variety logic
│   │   └── grocery.py                  # Ingredient scaling, merging, and shopping list generator
│   │
│   ├── middleware/                     # Custom HTTP middlewares
│   │   └── request_logger.py           # Structured request/response logging middleware
│   │
│   └── main.py                         # Application initialization & lifecycle events
│
├── dataset/                            # Data Engineering & Ingestion
│   ├── raw/                            # Source Kaggle CSV directory
│   ├── processed/                      # Cleaned CSV files
│   └── scripts/                        # Executable pipeline stages
│       ├── 01_clean.py                 # Basic data cleaning & validation
│       ├── 02_normalize.py             # Ingredient normalization & categorizing
│       ├── 03_ingest_postgres.py       # SQL database insertion
│       └── 04_embed_chromadb.py        # Vector embedding generation & indexing
│
├── requirements.txt                    # Project package dependencies
└── README.md                           # Documentation overview
```

---

## 2. API Routes Layout

The API endpoints expose RESTful interfaces to the frontend client. In the MVP phase, authentication is marked as optional; user sessions can proceed anonymously (using cookie or header tracking tokens) or with full credentials.

### Authentication & Users
*   `POST /api/v1/auth/register` — Creates a new registered user.
*   `POST /api/v1/auth/login` — Authenticates user, issues JWT.
*   `POST /api/v1/auth/anonymous-session` — Generates a trackable guest user UUID and session token.
*   `GET /api/v1/users/profile` — Retrieves the current user's details.
*   `GET /api/v1/users/preferences` — Gets preferences (diet type, allergies, disliked ingredients, preferred cuisines).
*   `PUT /api/v1/users/preferences` — Updates dietary preferences and goals (creates or updates 1:1 user profile preference row).

### Recipe Recommendations & Search
*   `POST /api/v1/recipes/recommend/by-ingredients`
    *   **Description:** Suggests recipes matching user ingredients.
    *   **Payload:** List of selected ingredient IDs (quick-select) and an optional raw text string (manual type).
    *   **Response:** Ranked list of recipes with percentage ingredient match, cooking time, matching/missing ingredients, and basic nutrition summary.
*   `POST /api/v1/recipes/recommend/by-leftovers`
    *   **Description:** Specialized routing optimizing strictly for utilizing leftover ingredients to prevent food waste.
*   `GET /api/v1/recipes/{slug_or_id}` — Retrieves detailed recipe data (full instructions, ingredients list, nutritional details, image, and original source URL).

### Weekly Meal Planner
*   `POST /api/v1/meal-plans/generate`
    *   **Description:** Creates a 7-day meal plan based on preferences, calorie limits, and budget constraints.
    *   **Response:** A 7-day structure mapping days to breakfast, lunch, dinner, and snack slots.
*   `GET /api/v1/meal-plans/current` — Retrieves active meal plan for the current week.
*   `GET /api/v1/meal-plans/{id}` — Fetches a historic meal plan by ID.
*   `PUT /api/v1/meal-plans/{id}/status` — Marks a meal plan as completed or archived.

### Grocery List Management
*   `GET /api/v1/grocery-lists/current` — Compiles and returns the active grocery list mapped from the current meal plan.
*   `PATCH /api/v1/grocery-lists/items/{item_id}` — Toggles purchase status (`is_purchased` true/false) or updates item notes.

### User Feedback
*   `POST /api/v1/recipes/{id}/feedback` — Registers interactions (`like`, `dislike`, `save`, `cooked`) to train user profiles for future ranking.

---

## 3. Service Layer (Business Logic)

The service layer contains the pure domain logic of the application. Services are decoupled from FastAPI endpoints and database drivers. They coordinate data fetching via repositories and call external APIs (like Gemini or embedding models).

```
                      ┌──────────────────────┐
                      │    FastAPI Route     │
                      └──────────┬───────────┘
                                 │ Calls
                                 ▼
                      ┌──────────────────────┐
                      │    Service Layer     │
                      │  (Orchestrates Logic)│
                      └────┬────────────┬────┘
        Queries & Mutates  │            │ Queries Vectors
                           ▼            ▼
                      ┌──────────┐ ┌──────────┐
                      │Repository│ │ ChromaDB │
                      │  Layer   │ │ Service  │
                      └────┬─────┘ └──────────┘
                           │ Runs SQL Queries
                           ▼
                      ┌──────────┐
                      │PostgreSQL│
                      └──────────┘
```

### Key Service Signatures (Interface Stubs)

```python
# app/services/ingredient_parser.py
class IngredientParserService:
    def __init__(self, ingredient_repo: IngredientRepository):
        self.ingredient_repo = ingredient_repo

    async def parse_and_normalize(
        self, raw_text: str, selected_ids: list[UUID]
    ) -> list[NormalizedIngredient]:
        """
        1. Tokenizes raw text inputs.
        2. Cleans text, stripping units (e.g. "200g", "tbsp") and numbers.
        3. Queries repositories for database matching on names or aliases.
        4. Merges and de-duplicates results with selected_ids.
        5. Returns a unified list of normalized ingredient profiles.
        """
        pass

# app/services/recipe_search.py
class RecipeSearchService:
    def __init__(self, chroma_client: ChromaDBClient, recipe_repo: RecipeRepository):
        self.chroma_client = chroma_client
        self.recipe_repo = recipe_repo

    async def search_recipes_semantically(
        self, ingredients: list[NormalizedIngredient], limit: int = 20
    ) -> list[RecipeSearchResult]:
        """
        1. Formulates search string from normalized ingredient names.
        2. Requests vector search from ChromaDB recipes_collection.
        3. Extracts metadata recipe_ids.
        4. Queries RecipeRepository to load PostgreSQL data for matched IDs.
        """
        pass

# app/services/ranking.py
class RankingService:
    async def rank_and_filter(
        self,
        recipes: list[Recipe],
        user_preferences: UserPreferences,
        available_ingredients: list[NormalizedIngredient]
    ) -> list[RankedRecipe]:
        """
        1. Hard-filters out recipes containing disliked ingredients or allergies.
        2. Scores remaining recipes using a heuristic ranking formula:
           - Score = (W1 * MatchingIngredients%) + (W2 * PreferredCuisineMatch) - (W3 * CookingTimePenalty)
        3. Compiles final list sorted by descending match score.
        """
        pass

# app/services/nutrition.py
class NutritionService:
    def __init__(self, nutrition_repo: NutritionRepository):
        self.nutrition_repo = nutrition_repo

    async def calculate_recipe_nutrition(self, recipe: Recipe) -> NutritionSummary:
        """
        Calculates macros for recipes lacking aggregate nutrition data.
        Fetches nutrition metrics of component ingredients and scales based on quantity.
        """
        pass
```

---

## 4. Repository Layer (Data Access)

The repository layer abstracts all database persistence mechanisms behind clean interfaces. All SQLAlchemy session executions occur within repositories, isolating SQL operations from business services.

### Base Repository Interface
```python
# app/repositories/base.py
class BaseRepository[ModelType, CreateSchema, UpdateSchema]:
    def __init__(self, db_session: AsyncSession, model: type[ModelType]):
        self.db = db_session
        self.model = model

    async def get(self, id: UUID) -> ModelType | None: ...
    async def get_multi(self, skip: int = 0, limit: int = 100) -> list[ModelType]: ...
    async def create(self, schema: CreateSchema) -> ModelType: ...
    async def update(self, db_obj: ModelType, schema: UpdateSchema) -> ModelType: ...
    async def delete(self, id: UUID) -> ModelType: ...
```

### Entity-Specific Repositories
*   **UserRepository:** Handles authentication registration queries, updates user statuses, and fetches user entities.
*   **PreferenceRepository:** Manages 1:1 `preferences` table CRUD matching on `user_id`.
*   **RecipeRepository:** Performs advanced queries to fetch instructions, images, and source URL metadata for list results returned by ChromaDB. Exposes methods like `get_by_slug` and `get_recipes_by_ids`.
*   **IngredientRepository:** Resolves input tokens against canonical names and aliases. Implements GIN-based array checks:
    `WHERE aliases @> ARRAY[:alias_token]`.
*   **MealPlanRepository:** Queries and persists meal schedule assignments into `meal_plans` and `meal_plan_recipes` tables.
*   **GroceryListRepository:** Groups recipe ingredient mappings across a meal plan, sums matching quantities, merges units, and manages the database transactional state during grocery compilation.
*   **UserFeedbackRepository:** Upserts interaction signals (`like`, `dislike`, `save`) and verifies constraints to ensure uniqueness per user+recipe+type.

---

## 5. ChromaDB Integration Design

ChromaDB acts as the semantic index. It is set up as a standalone client component inside the backend stack.

### Collection Layout
*   **Collection Name:** `recipes_collection`
*   **Distance Metric:** `cosine`

### Document Vector Strategy
Documents in the collection are indexed using structured text chunks to maximize semantic query matches:
```text
"{RecipeName} | Cuisine: {Cuisine} | Ingredients: {Ingredients} | Instructions: {Instructions_Snippet}"
```
*   **RecipeName:** Raw translated dish title.
*   **Cuisine:** Normalized regional label.
*   **Ingredients:** Comma-separated list of ingredients.
*   **Instructions_Snippet:** Truncated instruction text (first 300 characters) to ground the vector in preparation techniques.

### Metadata Schema
To support high-performance server-side filtering, each vector retains structured metadata:
```json
{
  "recipe_id": "UUID string (Foreign Key mapping to PostgreSQL recipes.id)",
  "cuisine": "string (e.g. 'Punjabi')",
  "diet_type": "string (e.g. 'vegetarian')",
  "cooking_time_min": 45,
  "ingredient_count": 8
}
```

### Retrieval Logic
When queries execute:
1. User ingredients are concatenated: `"potato, onion, tomato"`.
2. The query is embedded via the selected embedding API (e.g. Gemini embedding or Sentence-Transformer model).
3. ChromaDB executes a query against `recipes_collection`.
4. Metadata filtering can pre-exclude items (e.g. `{"diet_type": "vegetarian"}`).
5. Returns a list of `recipe_id` values and matching scores.

---

## 6. Ingestion Pipeline Orchestration

The ingestion pipeline converts the raw CSV dataset into clean, fully-indexed PostgreSQL and ChromaDB stores. The execution is coordinated by separate step scripts.

```
┌───────────────────────────────────────────────────────────────────┐
│                     01_clean.py (Data Clean)                      │
│ - Reads raw Kaggle CSV, strips nulls & invalid characters         │
│ - Normalizes cuisine strings & parses TotalTimeInMins to integer   │
│ - Generates unique URL-safe slugs for recipe entries              │
└─────────────────────────────────┬─────────────────────────────────┘
                                  │ Outputs: recipes_clean.csv
                                  ▼
┌───────────────────────────────────────────────────────────────────┐
│                 02_normalize.py (Ingredient Norm)                 │
│ - Splits ingredients strings by comma delimiter                   │
│ - Matches tokens against alias dictionary; maps to canonical term │
│ - Classifies categories & flags staple ingredients (is_common)    │
└─────────────────────────────────┬─────────────────────────────────┘
                                  │ Outputs: ingredients.csv, recipe_ingredients.csv
                                  ▼
┌───────────────────────────────────────────────────────────────────┐
│               03_ingest_postgres.py (SQL Load)                    │
│ - Connects via SQLAlchemy, executes transaction bulk upserts       │
│ - Ingests: ingredients -> recipes -> recipe_ingredients            │
│ - Resolves and populates relational key dependencies              │
└─────────────────────────────────┬─────────────────────────────────┘
                                  │ Accesses IDs from PostgreSQL
                                  ▼
┌───────────────────────────────────────────────────────────────────┐
│               04_embed_chromadb.py (Vector Load)                  │
│ - Iterates over recipes database table                            │
│ - Builds structured document strings & generates embeddings       │
│ - Upserts vectors into ChromaDB matching PG recipes.id            │
└───────────────────────────────────────────────────────────────────┘
```

---

## 7. Authentication Strategy

The authentication layout supports a low-friction entry barrier for the MVP while keeping user tracking secure.

### Authentication Flow (Hybrid Model)
1.  **Anonymous/Guest Mode (MVP Default):**
    *   If no auth token is provided, the client requests a session via `POST /api/v1/auth/anonymous-session`.
    *   The backend creates a database user with `is_anonymous = True` and returns a temporary token containing a guest UUID.
    *   Dietary preferences are saved normally against this guest ID in the database.
2.  **Registered Mode:**
    *   Users create accounts by providing an email and password.
    *   The database upserts their anonymous account or registers a clean record (`is_anonymous = False`).
    *   Passwords are encrypted using **bcrypt**.
    *   Issues an **OAuth2 JWT Token** signed with a HS256 key.

### Dependency Injection Rules
Endpoints requesting authentication resolve user objects via FastAPI's `Depends`:
*   `get_current_user`: Decodes JWT. Validates the user exists in PostgreSQL. Returns the `User` ORM model.
*   `get_current_active_user`: Enforces `is_active == True`.

---

## 8. Logging Strategy

Structured logging is enforced to simplify backend diagnostics and request profiling.

### Logging Configuration
*   **Library:** Standard Python `logging` module configured with a JSON/structured formatter for production, and colorized console logs for local development.
*   **Log Level Configuration:** Controlled via the `.env` variable (`LOG_LEVEL`). Defaults to `INFO` in production, `DEBUG` in staging/development.

### Request Middleware Integration
A custom HTTP middleware runs on every API request:
1.  Generates a unique UUID `request_id` if not already present in the incoming header.
2.  Sets the `request_id` in a contextvar context wrapper so all nested logs inside the services layer print with the active request identification context.
3.  Logs on request entry: `Method`, `Path`, `IP Address`.
4.  Intercepts exceptions, log traces with error levels, and logs request exit: `Status Code`, `Execution Duration (ms)`.

### Exception Handler Logging
Centralized exception overrides catch database constraints, API request validations (Pydantic), and system faults, logging them with context identifiers before converting them to sanitized JSON HTTP error responses for the client UI.
