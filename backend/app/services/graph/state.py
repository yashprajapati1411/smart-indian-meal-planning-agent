import uuid
from typing import TypedDict, Optional, List, Dict, Any
from langchain_core.messages import BaseMessage

from app.schemas.conversation import IntentType
from app.schemas.recommendation import RecommendationResponse
from app.schemas.meal_plan import MealPlanResponse
from app.schemas.retrieval import VectorResult
from app.schemas.agent import ToolCallRequest, ToolResult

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

    # Agent Control (Phase 12)
    agent_scratchpad: List[BaseMessage]
    agent_iterations: int
    agent_decision: str

    # Tool Execution Tracking (Phase 12)
    pending_tool_calls: List[ToolCallRequest]
    tool_results: List[ToolResult]
    tools_called: List[str]

    # Response Control (Phase 12)
    follow_up_question: Optional[str]
    needs_clarification: bool

    # Observability (Phase 12)
    agent_reasoning_trace: List[str]

    # Parallel Retrieval tracks (Legacy / Phase 11)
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
