
from uuid import UUID
from typing import Optional

from app.schemas.conversation import ChatRequest, ChatResponse, IntentType
from app.services.recipe_search import RecipeSearchService
from app.services.ranking import RankingService
from app.services.meal_planner import MealPlannerService
from app.services.ingredient_parser import IngredientParserService
from app.repositories.preference import PreferenceRepository
from app.repositories.recipe import RecipeRepository
from app.schemas.recommendation import RecommendationResponse
from app.services.session import SessionService
from app.services.memory import MemoryService
from app.services.retrieval import RetrievalService
from app.services.graph.tool_registry import build_tool_registry

class ConversationalService:
    """
    Orchestrates user messages into structured service calls.
    Translates intent and entities into either recommendations or meal plans.
    """
    def __init__(
        self,
        ingredient_parser: IngredientParserService,
        preference_repo: PreferenceRepository,
        recipe_search: RecipeSearchService,
        ranking: RankingService,
        meal_planner: MealPlannerService,
        session_service: SessionService,
        memory_service: MemoryService,
        retrieval_service: RetrievalService,
        recipe_repo: RecipeRepository
    ):
        self.ingredient_parser = ingredient_parser
        self.preference_repo = preference_repo
        self.recipe_search = recipe_search
        self.ranking = ranking
        self.meal_planner = meal_planner
        self.session_service = session_service
        self.memory_service = memory_service
        self.retrieval_service = retrieval_service
        self.recipe_repo = recipe_repo

        # Phase 12: Instantiate stateless ToolRegistry
        self.tool_registry = build_tool_registry()

    async def process_message(self, request: ChatRequest) -> ChatResponse:
        # 1. Manage Session
        session_id = request.session_id
        if not session_id:
            session = await self.session_service.create_session(user_id=request.user_id, title=request.message[:50])
            session_id = session.id

        # 2. Use globally compiled graph
        from app.services.graph.workflow import compiled_conversational_graph
        graph = compiled_conversational_graph

        # 3. Load Preferences
        preferences = None
        if request.user_id:
            preferences = await self.preference_repo.get_user_preferences(request.user_id)

        # 4. Initial State
        initial_state = {
            "session_id": str(session_id),
            "user_id": request.user_id,
            "user_message": request.message,
            "preferences": preferences,
            # Phase 12 Agent Control
            "agent_scratchpad": [],
            "agent_iterations": 0,
            "tool_results": [],
            "tools_called": [],
            "pending_tool_calls": [],
            "agent_decision": "",
            "needs_clarification": False,
            "follow_up_question": None,
            "agent_reasoning_trace": [],
            # Legacy Context
            "raw_ingredients": [],
            "parsed_ingredients": [],
            "meal_type": None,
            "days": None,
            "intent": None,
            "db_candidates": None,
            "vector_candidates": None,
            "normalized_candidates": None,
            "candidate_sources": None,
            "sql_count": 0,
            "vector_count": 0,
            "merged_count": 0,
            "retrieval_time_ms": 0.0,
            "vector_latency_ms": 0.0,
            "retrieval_strategy": "hybrid",
            "recommendations": None,
            "meal_plan": None,
            "reply_text": ""
        }

        # Dependency Injection via config
        config = {
            "configurable": {
                "session_service": self.session_service,
                "memory_service": self.memory_service,
                "ingredient_parser": self.ingredient_parser,
                "recipe_search": self.recipe_search,
                "retrieval_service": self.retrieval_service,
                "recipe_repo": self.recipe_repo,
                "ranking_service": self.ranking,
                "meal_planner": self.meal_planner,
                # Phase 12 Config
                "tool_registry": self.tool_registry,
                "max_agent_iterations": 5,
                "user_id": request.user_id,
                "preferences": preferences
            }
        }

        # 5. Invoke Graph
        final_state = await graph.ainvoke(initial_state, config=config)

        # Extract intent safely
        final_intent = final_state.get("intent", IntentType.UNKNOWN)
        if isinstance(final_intent, str):
            try:
                final_intent = IntentType(final_intent)
            except ValueError:
                final_intent = IntentType.UNKNOWN

        # 6. Session Touch
        await self.session_service.touch_session(session_id, final_intent.value if isinstance(final_intent, IntentType) else final_intent)

        return ChatResponse(
            user_id=request.user_id,
            session_id=session_id,
            intent_detected=final_intent,
            reply_text=final_state.get("reply_text", ""),
            recommendations=final_state.get("recommendations"),
            meal_plan=final_state.get("meal_plan"),
            metadata={
                "parsed_ingredients": final_state.get("parsed_ingredients"),
                "meal_type": final_state.get("meal_type"),
                "extracted_days": final_state.get("days"),
                "sql_count": final_state.get("sql_count", 0),
                "vector_count": final_state.get("vector_count", 0),
                "merged_count": final_state.get("merged_count", 0),
                "retrieval_time_ms": final_state.get("retrieval_time_ms", 0.0),
                "vector_latency_ms": final_state.get("vector_latency_ms", 0.0),
                "retrieval_strategy": final_state.get("retrieval_strategy", "hybrid"),
                "candidate_sources": final_state.get("candidate_sources"),
                # Phase 12 Observability
                "tools_called": final_state.get("tools_called", []),
                "agent_iterations": final_state.get("agent_iterations", 0)
            }
        )
