import uuid
from typing import TypedDict, Optional, List, Dict, Any
from app.schemas.conversation import IntentType
from app.schemas.recommendation import RecommendationResponse
from app.schemas.meal_plan import MealPlanResponse

class GraphState(TypedDict):
    # Session Details
    session_id: str
    user_id: Optional[uuid.UUID]
    user_message: str
    preferences: Optional[Any]  # Preference object
    
    # Context (Loaded + Extracted)
    raw_ingredients: List[str]        # LLM extracted raw names
    parsed_ingredients: List[str]     # Post-IngredientParserService
    meal_type: Optional[str]
    days: Optional[int]
    intent: Optional[IntentType]
    
    # Tool Outputs
    recommendations: Optional[List[RecommendationResponse]]
    meal_plan: Optional[MealPlanResponse]
    
    # Final Output
    reply_text: str
