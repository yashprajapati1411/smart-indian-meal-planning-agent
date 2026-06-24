from enum import Enum
from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field

from app.schemas.recommendation import RecommendationResponse
from app.schemas.meal_plan import MealPlanResponse
from app.services.types import NutritionSummary


class AgentAction(str, Enum):
    CALL_TOOL = "CALL_TOOL"
    ASK_USER = "ASK_USER"
    RESPOND = "RESPOND"


class ToolCallRequest(BaseModel):
    tool_name: str
    tool_args: Dict[str, Any]


class AgentDecision(BaseModel):
    action: AgentAction = Field(
        description="The agent's next action: CALL_TOOL, ASK_USER, or RESPOND."
    )
    tool_calls: List[ToolCallRequest] = Field(
        default_factory=list,
        description="List of tools to call. Populated only when action=CALL_TOOL."
    )
    needs_clarification: bool = Field(
        default=False,
        description="True when the agent is asking a follow-up question."
    )
    clarification_question: Optional[str] = Field(
        default=None,
        description="The clarifying question to ask the user. Populated only when action=ASK_USER."
    )
    reasoning: str = Field(
        default="",
        description="Brief reasoning trace (used in agent_reasoning_trace in GraphState only)."
    )


class RecipeSearchResult(BaseModel):
    """Typed output for search_recipes and search_recipes_by_query tools."""
    recommendations: List[RecommendationResponse]
    sql_count: int
    vector_count: int
    merged_count: int
    retrieval_strategy: str   # sql_only | vector_only | hybrid | memory_fallback


class MealPlanResult(BaseModel):
    """Typed output for generate_meal_plan tool."""
    meal_plan: MealPlanResponse


class RecipeDetailResult(BaseModel):
    """Typed output for get_recipe_details tool."""
    recipe_id: Optional[str]
    name: Optional[str]
    cuisine: Optional[str]
    diet_type: Optional[str]
    cooking_time_min: Optional[int]
    ingredients: List[str]
    nutrition_summary: Optional[NutritionSummary]
    found: bool   # False if recipe was not found


class ConversationContextResult(BaseModel):
    """Typed output for get_conversation_context tool."""
    ingredients: List[str]
    meal_type: Optional[str]
    days: Optional[int]
    last_intent: Optional[str]
    tools_called_history: List[str]
    recent_messages: List[str]


# Union of all possible tool result payloads
ToolResultPayload = Union[
    RecipeSearchResult,
    MealPlanResult,
    RecipeDetailResult,
    ConversationContextResult,
]


class ToolResult(BaseModel):
    """Typed result envelope for every tool execution."""
    tool_name: str
    call_id: str
    success: bool
    result: Optional[ToolResultPayload] = None
    error: Optional[str] = None
    confidence: float = 1.0    # 0.0–1.0; degraded on fallback paths
    latency_ms: float = 0.0
