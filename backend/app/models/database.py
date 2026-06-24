import uuid
from sqlalchemy import (
    Column, String, Boolean, SmallInteger, Numeric, Text,
    TIMESTAMP, ForeignKey, UniqueConstraint, CheckConstraint,
    Enum as SAEnum, Index
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.models.base import Base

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
    preferences = relationship("Preference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    feedback    = relationship("UserFeedback", back_populates="user", cascade="all, delete-orphan")


# ──────────────────────────────────────────────
# preferences
# ──────────────────────────────────────────────
class Preference(Base):
    __tablename__ = "preferences"

    id                   = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id              = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    diet_type            = Column(SAEnum("vegetarian", "non_vegetarian", "vegan", "eggetarian", name="diet_type_enum", native_enum=False), nullable=False, default="vegetarian")
    spice_level          = Column(SAEnum("mild", "medium", "spicy", name="spice_level_enum", native_enum=False), nullable=False, default="medium")
    favorite_cuisines    = Column(ARRAY(String), default=list)
    health_goals         = Column(ARRAY(String), default=list)
    allergies            = Column(ARRAY(String), default=list)
    disliked_ingredients = Column(ARRAY(String), default=list)
    family_size          = Column(SmallInteger, default=2)
    weekly_budget_inr    = Column(Numeric(10, 2))
    created_at           = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at           = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("family_size >= 1", name="chk_family_size"),
    )

    # Relationships
    user = relationship("User", back_populates="preferences")


# ──────────────────────────────────────────────
# recipes
# ──────────────────────────────────────────────
class Recipe(Base):
    __tablename__ = "recipes"

    id               = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug             = Column(String(600), unique=True, nullable=False)
    name             = Column(String(500), nullable=False)
    cuisine          = Column(String(100), nullable=False, index=True)
    meal_type        = Column(SAEnum("breakfast", "lunch", "dinner", "snack", "any", name="meal_type_enum", native_enum=False), default="any", index=True)
    cooking_time_min = Column(SmallInteger, index=True)
    instructions     = Column(Text, nullable=False)
    servings         = Column(SmallInteger)
    ingredient_count = Column(SmallInteger)
    source_url       = Column(String(2048))
    image_url        = Column(String(2048))
    diet_type        = Column(SAEnum("vegetarian", "non_vegetarian", "vegan", "eggetarian", name="diet_type_enum", native_enum=False), default="vegetarian", index=True)
    is_published     = Column(Boolean, nullable=False, default=True, index=True)
    created_at       = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at       = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("cooking_time_min > 0", name="chk_cooking_time_min"),
        CheckConstraint("servings >= 1", name="chk_servings"),
    )

    # Relationships
    recipe_ingredients = relationship("RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan")
    nutrition          = relationship("NutritionData", back_populates="recipe", uselist=False, cascade="all, delete-orphan")
    feedback           = relationship("UserFeedback", back_populates="recipe", cascade="all, delete-orphan")


# ──────────────────────────────────────────────
# ingredients
# ──────────────────────────────────────────────
class Ingredient(Base):
    __tablename__ = "ingredients"

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name       = Column(String(200), unique=True, nullable=False)
    slug       = Column(String(200), unique=True, nullable=False)
    aliases    = Column(ARRAY(String), default=list)
    category   = Column(SAEnum(
        "vegetables", "spices", "masalas", "grains_flours", "dairy",
        "lentils_legumes", "oils_fats", "herbs", "nuts_seeds", "protein", "other",
        name="ingredient_category_enum", native_enum=False
    ), nullable=False, default="other", index=True)
    is_common  = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    recipe_ingredients = relationship("RecipeIngredient", back_populates="ingredient")


# ──────────────────────────────────────────────
# recipe_ingredients
# ──────────────────────────────────────────────
class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id            = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipe_id     = Column(UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    ingredient_id = Column(UUID(as_uuid=True), ForeignKey("ingredients.id", ondelete="RESTRICT"), nullable=False, index=True)
    quantity      = Column(Numeric(10, 3))
    unit          = Column(SAEnum(
        "grams", "kg", "ml", "liters", "cups", "tbsp", "tsp", "pieces", "bunch", "pinch", "to_taste", "as_needed",
        name="unit_enum", native_enum=False
    ))
    preparation   = Column(String(100))
    is_optional   = Column(Boolean, nullable=False, default=False)
    sort_order    = Column(SmallInteger, default=0)

    __table_args__ = (
        UniqueConstraint("recipe_id", "ingredient_id", name="uq_recipe_ingredient"),
    )

    # Relationships
    recipe     = relationship("Recipe", back_populates="recipe_ingredients")
    ingredient = relationship("Ingredient", back_populates="recipe_ingredients")


# ──────────────────────────────────────────────
# nutrition_data
# ──────────────────────────────────────────────
class NutritionData(Base):
    __tablename__ = "nutrition_data"

    id              = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipe_id       = Column(UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    serving_size    = Column(String(50), default="1 serving")
    calories_kcal   = Column(Numeric(8, 2), index=True)
    protein_g       = Column(Numeric(8, 2), index=True)
    carbohydrates_g = Column(Numeric(8, 2))
    fat_g           = Column(Numeric(8, 2))
    fiber_g         = Column(Numeric(8, 2))
    sodium_mg       = Column(Numeric(8, 2))
    sugar_g         = Column(Numeric(8, 2))
    data_source     = Column(String(100), default="estimated")
    calculated_at   = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("calories_kcal >= 0", name="chk_calories_kcal_positive"),
        CheckConstraint("protein_g >= 0", name="chk_protein_g_positive"),
    )

    # Relationships
    recipe = relationship("Recipe", back_populates="nutrition")


# ──────────────────────────────────────────────
# user_feedback
# ──────────────────────────────────────────────
class UserFeedback(Base):
    __tablename__ = "user_feedback"

    id            = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id       = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipe_id     = Column(UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    feedback_type = Column(SAEnum("like", "dislike", "save", "cooked", "rated", name="feedback_type_enum", native_enum=False), nullable=False, index=True)
    rating        = Column(SmallInteger)
    notes         = Column(Text)
    created_at    = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("user_id", "recipe_id", "feedback_type", name="uq_user_recipe_feedback"),
        CheckConstraint("rating IS NULL OR (rating BETWEEN 1 AND 5)", name="chk_rating_range"),
    )

    # Relationships
    user   = relationship("User", back_populates="feedback")
    recipe = relationship("Recipe", back_populates="feedback")

# ──────────────────────────────────────────────
# conversation_sessions
# ──────────────────────────────────────────────
class ConversationSession(Base):
    __tablename__ = "conversation_sessions"

    id               = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id          = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    title            = Column(String(255), nullable=True)
    last_intent      = Column(String(100), nullable=True)
    last_activity_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    created_at       = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at       = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    user     = relationship("User")
    messages = relationship("ConversationMessage", back_populates="session", cascade="all, delete-orphan", order_by="ConversationMessage.created_at")

# ──────────────────────────────────────────────
# conversation_messages
# ──────────────────────────────────────────────
class ConversationMessage(Base):
    __tablename__ = "conversation_messages"

    id               = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id       = Column(UUID(as_uuid=True), ForeignKey("conversation_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role             = Column(SAEnum("user", "assistant", "system", name="message_role_enum", native_enum=False), nullable=False)
    content          = Column(Text, nullable=False)
    intent_snapshot  = Column(String(100), nullable=True)
    parsed_entities  = Column(JSONB, nullable=True)
    created_at       = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False, index=True)

    # Relationships
    session = relationship("ConversationSession", back_populates="messages")
