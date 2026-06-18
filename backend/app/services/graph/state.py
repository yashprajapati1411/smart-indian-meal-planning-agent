import uuid
from typing import TypedDict, Optional, List, Dict, Any
from app.schemas.conversation import IntentType
from app.schemas.recommendation import RecommendationResponse
from app.schemas.meal_plan import MealPlanResponse

from app.schemas.retrieval import VectorResult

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
    
    # Parallel Retrieval tracks
    db_candidates: Optional[List[Any]]          # SQL track output
    vector_candidates: Optional[List[VectorResult]]  # Vector track output
    normalized_candidates: Optional[List[Any]]  # Hydrated, deduped Recipes
    candidate_sources: Optional[Dict[str, Any]]  # candidate source mappings

    # Retrieval Metadata
    sql_count: int
    vector_count: int
    merged_count: int
    retrieval_time_ms: float
    vector_latency_ms: float
    retrieval_strategy: str

    # Tool Outputs
    recommendations: Optional[List[RecommendationResponse]]
    meal_plan: Optional[MealPlanResponse]
    
    # Final Output
    reply_text: str
