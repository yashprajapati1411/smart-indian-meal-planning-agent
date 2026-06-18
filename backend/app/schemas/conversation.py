from uuid import UUID
from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from typing import Any

from app.schemas.recommendation import RecommendationResponse
from app.schemas.meal_plan import MealPlanResponse

class IntentType(str, Enum):
    RECOMMEND_RECIPES = "RECOMMEND_RECIPES"
    GENERATE_MEAL_PLAN = "GENERATE_MEAL_PLAN"
    RECIPE_QNA = "RECIPE_QNA"
    UNKNOWN = "UNKNOWN"

class ChatRequest(BaseModel):
    user_id: UUID | None = None
    session_id: UUID | None = None
    message: str

class ChatResponse(BaseModel):
    user_id: UUID | None = None
    session_id: UUID
    intent_detected: IntentType
    reply_text: str

    recommendations: list[RecommendationResponse] | None = None
    meal_plan: MealPlanResponse | None = None

    metadata: dict[str, Any] | None = None

class MessageResponse(BaseModel):
    id: UUID
    role: str
    content: str
    parsed_entities: dict[str, Any] | None = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class SessionResponse(BaseModel):
    id: UUID
    title: str | None = None
    last_intent: str | None = None
    last_activity_at: datetime
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

