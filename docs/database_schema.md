# Production-Ready PostgreSQL Database Schema
## Smart Indian Meal Planning Agent

This document defines the complete relational database schema for the Smart Indian Meal Planning Agent. It is derived from the requirements in `PROJECT.md`, architecture decisions in `architecture_v1.md`, and the MVP dataset strategy in `dataset_v2.md`.

---

## 1. ER Diagram

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                                                                                  │
│   ┌─────────┐          ┌─────────────┐                                           │
│   │  users  │──1────M──│ preferences │                                           │
│   └────┬────┘          └─────────────┘                                           │
│        │                                                                         │
│        │ 1                                                                       │
│        │                                                                         │
│        M                                                                         │
│   ┌────┴──────────┐    ┌────────────────┐                                        │
│   │  meal_plans   │──1─┤ grocery_lists  │                                        │
│   └────┬──────────┘    └────────────────┘                                        │
│        │                                                                         │
│        │ M:N (via meal_plan_recipes)                                             │
│        │                                                                         │
│   ┌────┴──────┐         ┌─────────────────┐    ┌──────────────┐                 │
│   │  recipes  │──1────M─│recipe_ingredients│M──1│ ingredients  │                 │
│   └────┬──────┘         └─────────────────┘    └──────┬───────┘                 │
│        │                                              │                          │
│        │ 1                                            │                          │
│        │                                              │                          │
│   ┌────┴──────────┐                                   │                          │
│   │ nutrition_data│                                   │                          │
│   └───────────────┘                                   │                          │
│        │                                              │                          │
│   ┌────┴──────────┐                                   │                          │
│   │ user_feedback │──M────────────────────────────────┘                          │
│   └───────────────┘ (feedback on recipes, linked via recipe_id)                 │
│                                                                                  │
└──────────────────────────────────────────────────────────────────────────────────┘

Relationships Summary:
  users            1──M   preferences        (one user, one preference profile)
  users            1──M   meal_plans         (one user, many meal plans)
  users            1──M   user_feedback      (one user, many feedback entries)
  meal_plans       1──1   grocery_lists      (one plan generates one shopping list)
  meal_plans       M──N   recipes            (via meal_plan_recipes join table)
  recipes          1──1   nutrition_data     (one recipe, one nutrition record)
  recipes          1──M   recipe_ingredients (one recipe, many ingredient rows)
  recipes          1──M   user_feedback      (one recipe, many feedback entries)
  ingredients      1──M   recipe_ingredients (one ingredient, appears in many recipes)
```

---

## 2. Enumerations (PostgreSQL ENUMs)

Define shared ENUM types before creating tables to enforce data integrity at the database level.

```sql
-- Diet types aligned with PROJECT.md user profiles
CREATE TYPE diet_type_enum AS ENUM (
    'vegetarian',
    'non_vegetarian',
    'vegan',
    'eggetarian'
);

-- Spice preference levels
CREATE TYPE spice_level_enum AS ENUM (
    'mild',
    'medium',
    'spicy'
);

-- Recipe difficulty, derived from Ingredient-count
CREATE TYPE difficulty_enum AS ENUM (
    'easy',
    'medium',
    'hard'
);

-- Meal slots within a day
CREATE TYPE meal_type_enum AS ENUM (
    'breakfast',
    'lunch',
    'dinner',
    'snack',
    'any'
);

-- Ingredient category — maps to frontend UI quick-select tabs
CREATE TYPE ingredient_category_enum AS ENUM (
    'vegetables',
    'spices',
    'masalas',
    'grains_flours',
    'dairy',
    'lentils_legumes',
    'oils_fats',
    'herbs',
    'nuts_seeds',
    'protein',
    'other'
);

-- Unit of measurement for recipe ingredients
CREATE TYPE unit_enum AS ENUM (
    'grams',
    'kg',
    'ml',
    'liters',
    'cups',
    'tbsp',
    'tsp',
    'pieces',
    'bunch',
    'pinch',
    'to_taste',
    'as_needed'
);

-- User feedback interaction types
CREATE TYPE feedback_type_enum AS ENUM (
    'like',
    'dislike',
    'save',
    'cooked',
    'rated'
);

-- Grocery list status
CREATE TYPE grocery_status_enum AS ENUM (
    'draft',
    'active',
    'completed'
);

-- Meal plan status
CREATE TYPE plan_status_enum AS ENUM (
    'active',
    'completed',
    'archived'
);
```

---

## 3. Table Definitions

### 3.1 `users`

Stores registered user accounts. Authentication is optional for MVP — anonymous sessions can use preference data passed per-request.

```sql
CREATE TABLE users (
    id              UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    email           VARCHAR(255)    UNIQUE,                          -- NULL allowed for anonymous sessions
    password_hash   VARCHAR(255),                                    -- NULL for anonymous/OAuth users
    display_name    VARCHAR(100),
    is_active       BOOLEAN         NOT NULL DEFAULT TRUE,
    is_anonymous    BOOLEAN         NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE users IS 'Registered and anonymous user accounts. Auth is optional in MVP.';
COMMENT ON COLUMN users.is_anonymous IS 'TRUE for session-based anonymous users with no login.';
```

---

### 3.2 `preferences`

Stores each user's dietary preferences, cuisine choices, health goals, allergies, and disliked ingredients. One-to-one with `users`.

```sql
CREATE TABLE preferences (
    id                  UUID                PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID                NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    diet_type           diet_type_enum      NOT NULL DEFAULT 'vegetarian',
    spice_level         spice_level_enum    NOT NULL DEFAULT 'medium',
    favorite_cuisines   TEXT[]              DEFAULT '{}',            -- e.g., ARRAY['Gujarati','Punjabi']
    health_goals        TEXT[]              DEFAULT '{}',            -- e.g., ARRAY['weight_loss','high_protein']
    allergies           TEXT[]              DEFAULT '{}',            -- e.g., ARRAY['peanuts','gluten']
    disliked_ingredients TEXT[]             DEFAULT '{}',            -- ingredient IDs or names to exclude
    family_size         SMALLINT            DEFAULT 2 CHECK (family_size >= 1),
    weekly_budget_inr   NUMERIC(10, 2),                             -- optional, for grocery budgeting
    created_at          TIMESTAMPTZ         NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ         NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE preferences IS 'User dietary preferences, health goals, and restrictions. 1:1 with users.';
COMMENT ON COLUMN preferences.favorite_cuisines IS 'Array of preferred regional cuisines from PROJECT.md list.';
COMMENT ON COLUMN preferences.health_goals IS 'e.g., weight_loss, high_protein, diabetic_friendly, heart_healthy.';
```

---

### 3.3 `recipes`

Primary recipe table. Sourced from the Kaggle Cleaned Indian Recipes Dataset. All columns map directly from dataset columns per the mapping in `dataset_v2.md`.

```sql
CREATE TABLE recipes (
    id                  UUID                PRIMARY KEY DEFAULT gen_random_uuid(),
    name                VARCHAR(500)        NOT NULL,                -- TranslatedRecipeName
    cuisine             VARCHAR(100)        NOT NULL,                -- Cuisine (normalized)
    meal_type           meal_type_enum      DEFAULT 'any',           -- derived heuristic; default 'any'
    cooking_time_min    SMALLINT            CHECK (cooking_time_min > 0),  -- TotalTimeInMins
    difficulty          difficulty_enum     DEFAULT 'medium',        -- derived from Ingredient-count
    instructions        TEXT                NOT NULL,                -- TranslatedInstructions
    servings            SMALLINT            DEFAULT 2 CHECK (servings >= 1),
    ingredient_count    SMALLINT,                                    -- Ingredient-count (from dataset)
    source_url          VARCHAR(2048),                               -- URL (original source)
    image_url           VARCHAR(2048),                               -- image-url (from dataset)
    diet_type           diet_type_enum      DEFAULT 'vegetarian',    -- inferred from ingredients
    is_published        BOOLEAN             NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ         NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ         NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE recipes IS 'Recipe master table. Primary source is the Kaggle Cleaned Indian Recipes Dataset (~5930 rows).';
COMMENT ON COLUMN recipes.difficulty IS 'Derived: Ingredient-count <=5 → easy, <=10 → medium, >10 → hard.';
COMMENT ON COLUMN recipes.diet_type IS 'Inferred from parsed ingredients. Used for RAG embedding metadata.';
```

---

### 3.4 `ingredients`

Canonical ingredient dictionary. Normalized with aliases for multi-language support (Hindi, regional names). Supports the UI quick-select feature.

```sql
CREATE TABLE ingredients (
    id              UUID                        PRIMARY KEY DEFAULT gen_random_uuid(),
    name            VARCHAR(200)                NOT NULL UNIQUE,     -- canonical English name
    slug            VARCHAR(200)                NOT NULL UNIQUE,     -- URL-safe id e.g. "gram_flour"
    aliases         TEXT[]                      DEFAULT '{}',        -- ["besan","chana flour","chickpea flour"]
    category        ingredient_category_enum    NOT NULL DEFAULT 'other',
    is_common       BOOLEAN                     NOT NULL DEFAULT FALSE, -- pre-populate in UI quick-select
    calories_per_100g NUMERIC(8, 2),                                 -- for nutrition calculation
    created_at      TIMESTAMPTZ                 NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE ingredients IS 'Canonical ingredient dictionary extracted from Kaggle dataset and curated.';
COMMENT ON COLUMN ingredients.aliases IS 'Hindi/regional aliases for fuzzy matching user input (e.g., aloo→potato).';
COMMENT ON COLUMN ingredients.is_common IS 'TRUE if ingredient appears in >100 recipes; pre-loaded in UI tabs.';
COMMENT ON COLUMN ingredients.slug IS 'Human-readable unique key used in API paths and ChromaDB metadata.';
```

---

### 3.5 `recipe_ingredients`

Join table linking recipes to their ingredients with quantities. Normalized properly — no JSON blobs. One row per ingredient per recipe.

```sql
CREATE TABLE recipe_ingredients (
    id              UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    recipe_id       UUID            NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    ingredient_id   UUID            NOT NULL REFERENCES ingredients(id) ON DELETE RESTRICT,
    quantity        NUMERIC(10, 3),                                  -- NULL where unparseable from dataset
    unit            unit_enum,                                       -- NULL where unparseable from dataset
    preparation     VARCHAR(100),                                    -- e.g., "chopped", "grated", "sliced"
    is_optional     BOOLEAN         NOT NULL DEFAULT FALSE,
    sort_order      SMALLINT        DEFAULT 0,                       -- display order in recipe card

    CONSTRAINT uq_recipe_ingredient UNIQUE (recipe_id, ingredient_id)
);

COMMENT ON TABLE recipe_ingredients IS 'Normalized join table. Populated from Cleaned-Ingredients column via ingestion pipeline.';
COMMENT ON COLUMN recipe_ingredients.quantity IS 'Best-effort parsed. NULL when quantity is unspecified in source data.';
COMMENT ON COLUMN recipe_ingredients.preparation IS 'How the ingredient is prepared for this specific recipe (chopped, boiled, etc.).';
```

---

### 3.6 `nutrition_data`

Per-recipe nutritional summary. Not included in the Kaggle dataset — computed separately via NIN/USDA lookup against ingredient weights. One-to-one with `recipes`.

```sql
CREATE TABLE nutrition_data (
    id                  UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    recipe_id           UUID            NOT NULL UNIQUE REFERENCES recipes(id) ON DELETE CASCADE,
    serving_size        VARCHAR(50)     DEFAULT '1 serving',         -- e.g., "200g", "1 bowl"
    calories_kcal       NUMERIC(8, 2),
    protein_g           NUMERIC(8, 2),
    carbohydrates_g     NUMERIC(8, 2),
    fat_g               NUMERIC(8, 2),
    fiber_g             NUMERIC(8, 2),
    sodium_mg           NUMERIC(8, 2),
    sugar_g             NUMERIC(8, 2),
    data_source         VARCHAR(100)    DEFAULT 'estimated',         -- 'IFCT','USDA','estimated','edamam'
    calculated_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE nutrition_data IS '1:1 with recipes. Computed from ingredient weights against IFCT/USDA tables. Not in Kaggle dataset.';
COMMENT ON COLUMN nutrition_data.data_source IS 'Origin of nutritional data: IFCT, USDA, Edamam API, or estimated.';
```

---

### 3.7 `meal_plans`

Stores generated 7-day meal plans per user. Meal slot assignments are stored in the `meal_plan_recipes` junction table (not as JSON) for queryability.

```sql
CREATE TABLE meal_plans (
    id              UUID                PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID                NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           VARCHAR(200)        DEFAULT 'Weekly Meal Plan',
    start_date      DATE                NOT NULL,
    end_date        DATE                NOT NULL,
    family_size     SMALLINT            DEFAULT 2,
    health_goal     TEXT,                                            -- e.g., 'weight_loss'
    cuisine_pref    TEXT,                                            -- e.g., 'Gujarati'
    budget_inr      NUMERIC(10, 2),
    status          plan_status_enum    NOT NULL DEFAULT 'active',
    created_at      TIMESTAMPTZ         NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ         NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_dates CHECK (end_date >= start_date)
);

COMMENT ON TABLE meal_plans IS 'User-generated 7-day meal plans. Recipe assignments stored in meal_plan_recipes.';
```

---

### 3.8 `meal_plan_recipes`

Junction table assigning specific recipes to specific day + meal slot combinations within a meal plan.

```sql
CREATE TABLE meal_plan_recipes (
    id              UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    meal_plan_id    UUID            NOT NULL REFERENCES meal_plans(id) ON DELETE CASCADE,
    recipe_id       UUID            NOT NULL REFERENCES recipes(id) ON DELETE RESTRICT,
    plan_date       DATE            NOT NULL,                        -- specific day within plan range
    meal_slot       meal_type_enum  NOT NULL,                        -- breakfast/lunch/dinner/snack

    CONSTRAINT uq_plan_slot UNIQUE (meal_plan_id, plan_date, meal_slot)
);

COMMENT ON TABLE meal_plan_recipes IS 'Assigns recipes to day+slot pairs within a meal plan. Replaces JSON plan_details blob.';
```

---

### 3.9 `grocery_lists`

Auto-generated shopping lists derived from a meal plan. Items are aggregated from `recipe_ingredients` and stored as normalized rows.

```sql
CREATE TABLE grocery_lists (
    id              UUID                    PRIMARY KEY DEFAULT gen_random_uuid(),
    meal_plan_id    UUID                    NOT NULL UNIQUE REFERENCES meal_plans(id) ON DELETE CASCADE,
    status          grocery_status_enum     NOT NULL DEFAULT 'draft',
    generated_at    TIMESTAMPTZ             NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ             NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE grocery_lists IS '1:1 with meal_plans. Items are in grocery_list_items for normalization.';
```

---

### 3.10 `grocery_list_items`

Individual ingredient line items within a grocery list. Aggregated from `recipe_ingredients` across all recipes in a meal plan.

```sql
CREATE TABLE grocery_list_items (
    id                  UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    grocery_list_id     UUID            NOT NULL REFERENCES grocery_lists(id) ON DELETE CASCADE,
    ingredient_id       UUID            NOT NULL REFERENCES ingredients(id) ON DELETE RESTRICT,
    total_quantity      NUMERIC(10, 3),
    unit                unit_enum,
    is_purchased        BOOLEAN         NOT NULL DEFAULT FALSE,
    notes               VARCHAR(200),                               -- e.g., "from pantry", "buy fresh"

    CONSTRAINT uq_list_ingredient UNIQUE (grocery_list_id, ingredient_id)
);

COMMENT ON TABLE grocery_list_items IS 'Individual items in a grocery list. Aggregated from recipe_ingredients.';
```

---

### 3.11 `user_feedback`

Tracks user interactions with recipes (likes, dislikes, saves, cooked). Used by the Preference Agent and future recommendation learning loop.

```sql
CREATE TABLE user_feedback (
    id              UUID                PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID                NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipe_id       UUID                NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    feedback_type   feedback_type_enum  NOT NULL,
    rating          SMALLINT            CHECK (rating BETWEEN 1 AND 5), -- NULL unless feedback_type = 'rated'
    notes           TEXT,                                               -- optional free-text comment
    created_at      TIMESTAMPTZ         NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_user_recipe_feedback UNIQUE (user_id, recipe_id, feedback_type)
);

COMMENT ON TABLE user_feedback IS 'User interaction signals for preference learning. Deduped per user+recipe+type.';
COMMENT ON COLUMN user_feedback.rating IS '1–5 star rating. Only populated when feedback_type = rated.';
```

---

## 4. SQLAlchemy Models

```python
# backend/app/models/database.py
import uuid
from datetime import datetime, date
from sqlalchemy import (
    Column, String, Boolean, Integer, SmallInteger, Numeric, Text,
    Date, TIMESTAMP, ForeignKey, UniqueConstraint, CheckConstraint,
    ARRAY, Enum as SAEnum
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, DeclarativeBase
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


# ──────────────────────────────────────────────
# users
# ──────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"

    id            = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email         = Column(String(255), unique=True, nullable=True)
    password_hash = Column(String(255), nullable=True)
    display_name  = Column(String(100))
    is_active     = Column(Boolean, nullable=False, default=True)
    is_anonymous  = Column(Boolean, nullable=False, default=False)
    created_at    = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at    = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    preferences   = relationship("Preference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    meal_plans    = relationship("MealPlan", back_populates="user", cascade="all, delete-orphan")
    feedback      = relationship("UserFeedback", back_populates="user", cascade="all, delete-orphan")


# ──────────────────────────────────────────────
# preferences
# ──────────────────────────────────────────────
class Preference(Base):
    __tablename__ = "preferences"

    id                   = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id              = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    diet_type            = Column(SAEnum("vegetarian","non_vegetarian","vegan","eggetarian", name="diet_type_enum"), nullable=False, default="vegetarian")
    spice_level          = Column(SAEnum("mild","medium","spicy", name="spice_level_enum"), nullable=False, default="medium")
    favorite_cuisines    = Column(ARRAY(String), default=[])
    health_goals         = Column(ARRAY(String), default=[])
    allergies            = Column(ARRAY(String), default=[])
    disliked_ingredients = Column(ARRAY(String), default=[])
    family_size          = Column(SmallInteger, default=2)
    weekly_budget_inr    = Column(Numeric(10, 2))
    created_at           = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at           = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    user = relationship("User", back_populates="preferences")


# ──────────────────────────────────────────────
# recipes
# ──────────────────────────────────────────────
class Recipe(Base):
    __tablename__ = "recipes"

    id               = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name             = Column(String(500), nullable=False)
    cuisine          = Column(String(100), nullable=False)
    meal_type        = Column(SAEnum("breakfast","lunch","dinner","snack","any", name="meal_type_enum"), default="any")
    cooking_time_min = Column(SmallInteger)
    difficulty       = Column(SAEnum("easy","medium","hard", name="difficulty_enum"), default="medium")
    instructions     = Column(Text, nullable=False)
    servings         = Column(SmallInteger, default=2)
    ingredient_count = Column(SmallInteger)
    source_url       = Column(String(2048))
    image_url        = Column(String(2048))
    diet_type        = Column(SAEnum("vegetarian","non_vegetarian","vegan","eggetarian", name="diet_type_enum"), default="vegetarian")
    is_published     = Column(Boolean, nullable=False, default=True)
    created_at       = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at       = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    recipe_ingredients = relationship("RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan")
    nutrition          = relationship("NutritionData", back_populates="recipe", uselist=False, cascade="all, delete-orphan")
    feedback           = relationship("UserFeedback", back_populates="recipe", cascade="all, delete-orphan")
    meal_plan_slots    = relationship("MealPlanRecipe", back_populates="recipe")


# ──────────────────────────────────────────────
# ingredients
# ──────────────────────────────────────────────
class Ingredient(Base):
    __tablename__ = "ingredients"

    id                = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name              = Column(String(200), nullable=False, unique=True)
    slug              = Column(String(200), nullable=False, unique=True)
    aliases           = Column(ARRAY(String), default=[])
    category          = Column(SAEnum(
        "vegetables","spices","masalas","grains_flours","dairy",
        "lentils_legumes","oils_fats","herbs","nuts_seeds","protein","other",
        name="ingredient_category_enum"
    ), nullable=False, default="other")
    is_common         = Column(Boolean, nullable=False, default=False)
    calories_per_100g = Column(Numeric(8, 2))
    created_at        = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    recipe_ingredients = relationship("RecipeIngredient", back_populates="ingredient")
    grocery_items      = relationship("GroceryListItem", back_populates="ingredient")


# ──────────────────────────────────────────────
# recipe_ingredients
# ──────────────────────────────────────────────
class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        UniqueConstraint("recipe_id", "ingredient_id", name="uq_recipe_ingredient"),
    )

    id            = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipe_id     = Column(UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False)
    ingredient_id = Column(UUID(as_uuid=True), ForeignKey("ingredients.id", ondelete="RESTRICT"), nullable=False)
    quantity      = Column(Numeric(10, 3))
    unit          = Column(SAEnum(
        "grams","kg","ml","liters","cups","tbsp","tsp","pieces","bunch","pinch","to_taste","as_needed",
        name="unit_enum"
    ))
    preparation   = Column(String(100))
    is_optional   = Column(Boolean, nullable=False, default=False)
    sort_order    = Column(SmallInteger, default=0)

    # Relationships
    recipe     = relationship("Recipe", back_populates="recipe_ingredients")
    ingredient = relationship("Ingredient", back_populates="recipe_ingredients")


# ──────────────────────────────────────────────
# nutrition_data
# ──────────────────────────────────────────────
class NutritionData(Base):
    __tablename__ = "nutrition_data"

    id                = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipe_id         = Column(UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, unique=True)
    serving_size      = Column(String(50), default="1 serving")
    calories_kcal     = Column(Numeric(8, 2))
    protein_g         = Column(Numeric(8, 2))
    carbohydrates_g   = Column(Numeric(8, 2))
    fat_g             = Column(Numeric(8, 2))
    fiber_g           = Column(Numeric(8, 2))
    sodium_mg         = Column(Numeric(8, 2))
    sugar_g           = Column(Numeric(8, 2))
    data_source       = Column(String(100), default="estimated")
    calculated_at     = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    recipe = relationship("Recipe", back_populates="nutrition")


# ──────────────────────────────────────────────
# meal_plans
# ──────────────────────────────────────────────
class MealPlan(Base):
    __tablename__ = "meal_plans"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="chk_dates"),
    )

    id           = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title        = Column(String(200), default="Weekly Meal Plan")
    start_date   = Column(Date, nullable=False)
    end_date     = Column(Date, nullable=False)
    family_size  = Column(SmallInteger, default=2)
    health_goal  = Column(String(100))
    cuisine_pref = Column(String(100))
    budget_inr   = Column(Numeric(10, 2))
    status       = Column(SAEnum("active","completed","archived", name="plan_status_enum"), nullable=False, default="active")
    created_at   = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at   = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    user          = relationship("User", back_populates="meal_plans")
    recipe_slots  = relationship("MealPlanRecipe", back_populates="meal_plan", cascade="all, delete-orphan")
    grocery_list  = relationship("GroceryList", back_populates="meal_plan", uselist=False, cascade="all, delete-orphan")


# ──────────────────────────────────────────────
# meal_plan_recipes
# ──────────────────────────────────────────────
class MealPlanRecipe(Base):
    __tablename__ = "meal_plan_recipes"
    __table_args__ = (
        UniqueConstraint("meal_plan_id", "plan_date", "meal_slot", name="uq_plan_slot"),
    )

    id           = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meal_plan_id = Column(UUID(as_uuid=True), ForeignKey("meal_plans.id", ondelete="CASCADE"), nullable=False)
    recipe_id    = Column(UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="RESTRICT"), nullable=False)
    plan_date    = Column(Date, nullable=False)
    meal_slot    = Column(SAEnum("breakfast","lunch","dinner","snack","any", name="meal_type_enum"), nullable=False)

    # Relationships
    meal_plan = relationship("MealPlan", back_populates="recipe_slots")
    recipe    = relationship("Recipe", back_populates="meal_plan_slots")


# ──────────────────────────────────────────────
# grocery_lists
# ──────────────────────────────────────────────
class GroceryList(Base):
    __tablename__ = "grocery_lists"

    id           = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meal_plan_id = Column(UUID(as_uuid=True), ForeignKey("meal_plans.id", ondelete="CASCADE"), nullable=False, unique=True)
    status       = Column(SAEnum("draft","active","completed", name="grocery_status_enum"), nullable=False, default="draft")
    generated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at   = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    meal_plan = relationship("MealPlan", back_populates="grocery_list")
    items     = relationship("GroceryListItem", back_populates="grocery_list", cascade="all, delete-orphan")


# ──────────────────────────────────────────────
# grocery_list_items
# ──────────────────────────────────────────────
class GroceryListItem(Base):
    __tablename__ = "grocery_list_items"
    __table_args__ = (
        UniqueConstraint("grocery_list_id", "ingredient_id", name="uq_list_ingredient"),
    )

    id               = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    grocery_list_id  = Column(UUID(as_uuid=True), ForeignKey("grocery_lists.id", ondelete="CASCADE"), nullable=False)
    ingredient_id    = Column(UUID(as_uuid=True), ForeignKey("ingredients.id", ondelete="RESTRICT"), nullable=False)
    total_quantity   = Column(Numeric(10, 3))
    unit             = Column(SAEnum(
        "grams","kg","ml","liters","cups","tbsp","tsp","pieces","bunch","pinch","to_taste","as_needed",
        name="unit_enum"
    ))
    is_purchased     = Column(Boolean, nullable=False, default=False)
    notes            = Column(String(200))

    # Relationships
    grocery_list = relationship("GroceryList", back_populates="items")
    ingredient   = relationship("Ingredient", back_populates="grocery_items")


# ──────────────────────────────────────────────
# user_feedback
# ──────────────────────────────────────────────
class UserFeedback(Base):
    __tablename__ = "user_feedback"
    __table_args__ = (
        UniqueConstraint("user_id", "recipe_id", "feedback_type", name="uq_user_recipe_feedback"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="chk_rating_range"),
    )

    id            = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id       = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    recipe_id     = Column(UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False)
    feedback_type = Column(SAEnum("like","dislike","save","cooked","rated", name="feedback_type_enum"), nullable=False)
    rating        = Column(SmallInteger)
    notes         = Column(Text)
    created_at    = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    user   = relationship("User", back_populates="feedback")
    recipe = relationship("Recipe", back_populates="feedback")
```

---

## 5. Indexing Strategy

```sql
-- ── users ─────────────────────────────────────────────────────────────────────
CREATE UNIQUE INDEX idx_users_email ON users(email) WHERE email IS NOT NULL;

-- ── recipes ───────────────────────────────────────────────────────────────────
CREATE INDEX idx_recipes_cuisine         ON recipes(cuisine);
CREATE INDEX idx_recipes_meal_type       ON recipes(meal_type);
CREATE INDEX idx_recipes_diet_type       ON recipes(diet_type);
CREATE INDEX idx_recipes_cooking_time    ON recipes(cooking_time_min);
CREATE INDEX idx_recipes_difficulty      ON recipes(difficulty);
CREATE INDEX idx_recipes_is_published    ON recipes(is_published) WHERE is_published = TRUE;
-- Full-text search on recipe name (supports typed search in frontend)
CREATE INDEX idx_recipes_name_fts        ON recipes USING GIN (to_tsvector('english', name));

-- ── ingredients ───────────────────────────────────────────────────────────────
CREATE INDEX idx_ingredients_category    ON ingredients(category);
CREATE INDEX idx_ingredients_is_common   ON ingredients(is_common) WHERE is_common = TRUE;
-- GIN index on aliases array for fast alias lookup during normalization
CREATE INDEX idx_ingredients_aliases     ON ingredients USING GIN (aliases);
-- Full-text search on ingredient name (supports quick-select search bar)
CREATE INDEX idx_ingredients_name_fts    ON ingredients USING GIN (to_tsvector('english', name));

-- ── recipe_ingredients ────────────────────────────────────────────────────────
CREATE INDEX idx_ri_recipe_id      ON recipe_ingredients(recipe_id);
CREATE INDEX idx_ri_ingredient_id  ON recipe_ingredients(ingredient_id);

-- ── nutrition_data ────────────────────────────────────────────────────────────
CREATE INDEX idx_nutrition_recipe_id     ON nutrition_data(recipe_id);
CREATE INDEX idx_nutrition_calories      ON nutrition_data(calories_kcal);
CREATE INDEX idx_nutrition_protein       ON nutrition_data(protein_g);

-- ── meal_plans ────────────────────────────────────────────────────────────────
CREATE INDEX idx_meal_plans_user_id      ON meal_plans(user_id);
CREATE INDEX idx_meal_plans_status       ON meal_plans(status);
CREATE INDEX idx_meal_plans_dates        ON meal_plans(start_date, end_date);

-- ── meal_plan_recipes ─────────────────────────────────────────────────────────
CREATE INDEX idx_mpr_meal_plan_id        ON meal_plan_recipes(meal_plan_id);
CREATE INDEX idx_mpr_recipe_id           ON meal_plan_recipes(recipe_id);
CREATE INDEX idx_mpr_plan_date           ON meal_plan_recipes(plan_date);

-- ── grocery_list_items ────────────────────────────────────────────────────────
CREATE INDEX idx_gli_grocery_list_id     ON grocery_list_items(grocery_list_id);
CREATE INDEX idx_gli_ingredient_id       ON grocery_list_items(ingredient_id);
CREATE INDEX idx_gli_is_purchased        ON grocery_list_items(is_purchased) WHERE is_purchased = FALSE;

-- ── user_feedback ─────────────────────────────────────────────────────────────
CREATE INDEX idx_feedback_user_id        ON user_feedback(user_id);
CREATE INDEX idx_feedback_recipe_id      ON user_feedback(recipe_id);
CREATE INDEX idx_feedback_type           ON user_feedback(feedback_type);
CREATE INDEX idx_feedback_created_at     ON user_feedback(created_at DESC);
```

---

## 6. Relationships Summary

| Table | Related Table | Type | FK Column | Cascade |
|---|---|---|---|---|
| `preferences` | `users` | Many→One | `user_id` | `DELETE CASCADE` |
| `meal_plans` | `users` | Many→One | `user_id` | `DELETE CASCADE` |
| `user_feedback` | `users` | Many→One | `user_id` | `DELETE CASCADE` |
| `user_feedback` | `recipes` | Many→One | `recipe_id` | `DELETE CASCADE` |
| `recipe_ingredients` | `recipes` | Many→One | `recipe_id` | `DELETE CASCADE` |
| `recipe_ingredients` | `ingredients` | Many→One | `ingredient_id` | `DELETE RESTRICT` |
| `nutrition_data` | `recipes` | One→One | `recipe_id` | `DELETE CASCADE` |
| `meal_plan_recipes` | `meal_plans` | Many→One | `meal_plan_id` | `DELETE CASCADE` |
| `meal_plan_recipes` | `recipes` | Many→One | `recipe_id` | `DELETE RESTRICT` |
| `grocery_lists` | `meal_plans` | One→One | `meal_plan_id` | `DELETE CASCADE` |
| `grocery_list_items` | `grocery_lists` | Many→One | `grocery_list_id` | `DELETE CASCADE` |
| `grocery_list_items` | `ingredients` | Many→One | `ingredient_id` | `DELETE RESTRICT` |

> **CASCADE vs RESTRICT rationale:**
> - `DELETE CASCADE` is used where child records are meaningless without the parent (e.g., deleting a user deletes their plans).
> - `DELETE RESTRICT` is used on `recipes` and `ingredients` FK references to prevent accidental deletion of shared data that may be referenced by other users' plans.

---

## 7. Key Design Decisions

| Decision | Rationale |
|---|---|
| **UUID primary keys** | Avoids sequential ID enumeration in APIs; safe for distributed ingestion pipelines |
| **PostgreSQL ENUM types** | Enforces controlled vocabulary at DB level; prevents invalid values from reaching the application |
| **Normalized `recipe_ingredients`** | One row per ingredient per recipe enables SQL-level ingredient match queries without JSON parsing |
| **Separate `meal_plan_recipes` table** | Makes weekly plan queryable by day/slot; avoids storing the entire plan as an opaque JSON blob |
| **Separate `grocery_list_items` table** | Enables per-item purchase tracking and aggregation queries; replaces the JSON items blob |
| **`is_common` flag on ingredients** | Lets the API serve pre-populated quick-select lists per category without a full table scan |
| **GIN index on `aliases`** | Supports fast `ANY(aliases)` lookups when normalizing typed user input to canonical ingredient IDs |
| **Full-text GIN indexes** | Enables `pg_tsvector` search on recipe names and ingredient names without an external search engine |
| **`RESTRICT` on recipe FK deletions** | Prevents orphaned meal plans if a recipe is deleted; requires explicit cleanup workflow |
| **`diet_type` on `recipes`** | Inferred during ingestion; stored denormalized on the recipe row for fast ChromaDB metadata filtering |
