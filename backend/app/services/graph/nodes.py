import json
import time
import asyncio
import uuid
from typing import Dict, Any, cast, List, Optional
from uuid import UUID
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from langchain_core.runnables.config import RunnableConfig
from pydantic import BaseModel, Field

from app.services.graph.state import GraphState
from app.services.session import SessionService
from app.services.memory import MemoryService
from app.services.ingredient_parser import IngredientParserService
from app.schemas.conversation import IntentType
from app.schemas.retrieval import VectorResult, RetrievedRecipe
from app.schemas.recommendation import RecommendationResponse
from app.repositories.recipe import RecipeRepository
from app.services.ranking import RankingService
from app.services.retrieval import RetrievalService
from app.services.graph.tool_registry import ToolRegistry
from app.schemas.agent import AgentDecision, ToolCallRequest, ToolResult, AgentAction
import os

class ExtractionSchema(BaseModel):
    """DEPRECATED: Legacy Extraction schema for Phase 9 and 10 backward compatibility."""
    intent: IntentType = Field(description="The intent of the user. Can be RECOMMEND_RECIPES, GENERATE_MEAL_PLAN, or UNKNOWN.")
    ingredients: list[str] = Field(description="List of raw ingredient names mentioned by the user.")
    meal_type: str | None = Field(None, description="The meal type mentioned (e.g., breakfast, lunch, dinner).")
    days: int | None = Field(None, description="The number of days for a meal plan.")

class GraphNodes:
    def __init__(self):
        # Initialize Gemini model once globally
        from app.core.config import settings
        api_key = settings.GOOGLE_API_KEY or settings.GEMINI_API_KEY or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set")
        self.llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash", google_api_key=api_key)
        self.agent_llm = self.llm.with_structured_output(AgentDecision)

    async def load_session_state_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Loads historical context from MemoryService and merges it."""
        memory_service: MemoryService = config["configurable"]["memory_service"]
        session_id = state["session_id"]
        context = await memory_service.get_context(session_id)

        # Load recent messages for agent_scratchpad
        try:
            msgs = await memory_service.message_repo.get_recent_messages(UUID(session_id), limit=10)
            formatted_msgs = []
            for m in reversed(msgs):
                if m.role == "user":
                    formatted_msgs.append(HumanMessage(content=m.content))
                elif m.role == "assistant":
                    formatted_msgs.append(AIMessage(content=m.content))
        except Exception:
            formatted_msgs = []

        return {
            "parsed_ingredients": context.get("ingredients", []),
            "meal_type": context.get("meal_type"),
            "days": context.get("days"),
            "agent_scratchpad": formatted_msgs,
            "agent_iterations": 0,
            "tool_results": [],
            "tools_called": [],
            "pending_tool_calls": [],
            "agent_decision": "",
            "needs_clarification": False,
            "follow_up_question": None,
            "agent_reasoning_trace": [],
            # Legacy defaults
            "db_candidates": None,
            "vector_candidates": None,
            "normalized_candidates": None,
            "candidate_sources": None,
            "sql_count": 0,
            "vector_count": 0,
            "merged_count": 0,
            "retrieval_time_ms": 0.0,
            "vector_latency_ms": 0.0,
            "retrieval_strategy": "hybrid"
        }

    async def agent_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """The core reasoning step. Calls the LLM with structured output schema."""
        tool_registry: ToolRegistry = config["configurable"]["tool_registry"]
        max_iterations = config["configurable"].get("max_agent_iterations", 5)

        if state.get("agent_iterations", 0) >= max_iterations:
            return {
                "agent_decision": AgentAction.RESPOND.value,
                "agent_reasoning_trace": state.get("agent_reasoning_trace", []) + ["Max iterations reached, forcing RESPOND."]
            }

        schemas = tool_registry.get_tool_schemas()

        sys_prompt = (
            "You are an intelligent Indian meal planning assistant. "
            "Never invent recipe names, ingredients, or nutritional values. "
            "If you have insufficient information, set action=ASK_USER. "
            "You can use the following tools: \n"
            + json.dumps(schemas, indent=2)
            + "\n\nAvailable context and past tool results:\n"
            + "\n".join([str(r.model_dump()) for r in state.get("tool_results", [])])
        )

        messages = [SystemMessage(content=sys_prompt)]
        messages.extend(state.get("agent_scratchpad", []))

        # Ensure user message is at the end if scratchpad doesn't have it
        if not messages or not isinstance(messages[-1], HumanMessage) or messages[-1].content != state["user_message"]:
             messages.append(HumanMessage(content=state["user_message"]))

        decision = await self.agent_llm.ainvoke(messages)
        if not decision: # fallback if parsing fails
            decision = AgentDecision(action=AgentAction.RESPOND)

        new_scratchpad = list(state.get("agent_scratchpad", []))
        if not any(isinstance(m, HumanMessage) and m.content == state["user_message"] for m in new_scratchpad):
             new_scratchpad.append(HumanMessage(content=state["user_message"]))

        new_scratchpad.append(AIMessage(content=f"Agent reasoning: {decision.reasoning}\nAction: {decision.action.value}"))

        trace = list(state.get("agent_reasoning_trace", []))
        if decision.reasoning:
            trace.append(decision.reasoning)

        return {
            "agent_decision": decision.action.value,
            "pending_tool_calls": decision.tool_calls,
            "needs_clarification": decision.needs_clarification,
            "follow_up_question": decision.clarification_question,
            "agent_iterations": state.get("agent_iterations", 0) + 1,
            "agent_scratchpad": new_scratchpad,
            "agent_reasoning_trace": trace
        }

    async def tool_execution_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Executes pending tool calls independently and collects typed results."""
        tool_registry: ToolRegistry = config["configurable"]["tool_registry"]
        pending = state.get("pending_tool_calls", [])

        new_results = []
        new_tools_called = list(state.get("tools_called", []))
        new_scratchpad = list(state.get("agent_scratchpad", []))

        updates = {}

        for call in pending:
            tool_name = call.tool_name
            tool_args = call.tool_args
            call_id = str(uuid.uuid4())

            try:
                fn = tool_registry.get_tool(tool_name)
                start_time = time.time()

                # 15.0 second timeout guard
                result_payload = await asyncio.wait_for(fn(tool_args, config), timeout=15.0)
                latency = (time.time() - start_time) * 1000.0

                # Default confidence
                confidence = 1.0
                if hasattr(result_payload, "retrieval_strategy"):
                    strat = getattr(result_payload, "retrieval_strategy")
                    if strat == "vector_only": confidence = 0.8
                    elif strat == "sql_only": confidence = 0.6
                    elif strat == "memory_fallback": confidence = 0.4

                if hasattr(result_payload, "found") and not getattr(result_payload, "found"):
                    confidence = 0.0

                if hasattr(result_payload, "recommendations") and not getattr(result_payload, "recommendations"):
                    confidence = 0.0

                tr = ToolResult(
                    tool_name=tool_name,
                    call_id=call_id,
                    success=True,
                    result=result_payload,
                    confidence=confidence,
                    latency_ms=latency
                )

                if tool_name in ["search_recipes", "search_recipes_by_query"] and hasattr(result_payload, "recommendations"):
                    updates["recommendations"] = result_payload.recommendations
                    updates["retrieval_strategy"] = getattr(result_payload, "retrieval_strategy", "hybrid")
                    updates["sql_count"] = getattr(result_payload, "sql_count", 0)
                    updates["vector_count"] = getattr(result_payload, "vector_count", 0)
                    updates["merged_count"] = getattr(result_payload, "merged_count", 0)
                    if "ingredients" in tool_args:
                        updates["parsed_ingredients"] = tool_args["ingredients"]

                if tool_name == "generate_meal_plan" and hasattr(result_payload, "meal_plan"):
                    updates["meal_plan"] = result_payload.meal_plan
                    if "days" in tool_args:
                        updates["days"] = tool_args["days"]
                    if "ingredients" in tool_args:
                        updates["parsed_ingredients"] = tool_args["ingredients"]

                if "meal_type" in tool_args:
                    updates["meal_type"] = tool_args["meal_type"]

            except asyncio.TimeoutError:
                tr = ToolResult(
                    tool_name=tool_name,
                    call_id=call_id,
                    success=False,
                    error="Tool execution timed out",
                    confidence=0.0
                )
            except Exception as e:
                import traceback
                traceback.print_exc()
                tr = ToolResult(
                    tool_name=tool_name,
                    call_id=call_id,
                    success=False,
                    error=str(e),
                    confidence=0.0
                )

            new_results.append(tr)
            new_tools_called.append(tool_name)
            new_scratchpad.append(ToolMessage(content=str(tr.model_dump()), tool_call_id=call_id))

        updates["tool_results"] = state.get("tool_results", []) + new_results
        updates["tools_called"] = new_tools_called
        updates["agent_scratchpad"] = new_scratchpad
        updates["pending_tool_calls"] = []
        return updates

    async def response_generator_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Generates natural language response based on tool outputs."""
        if state.get("needs_clarification") and state.get("follow_up_question"):
            sys_msg = SystemMessage(content="You are a helpful culinary assistant. Ask the user the following clarifying question naturally: " + state["follow_up_question"])
            resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
            return {"reply_text": resp.content, "intent": IntentType.UNKNOWN}

        tools_called = state.get("tools_called", [])
        intent = IntentType.UNKNOWN

        if "search_recipes" in tools_called or "search_recipes_by_query" in tools_called:
            intent = IntentType.RECOMMEND_RECIPES
        elif "generate_meal_plan" in tools_called:
            intent = IntentType.GENERATE_MEAL_PLAN
        elif "get_recipe_details" in tools_called:
            intent = IntentType.RECIPE_QNA

        reply = ""
        if intent == IntentType.RECOMMEND_RECIPES and state.get("recommendations"):
            recipes_text = ", ".join([r.name for r in state["recommendations"][:3]])
            sys_msg = SystemMessage(content="You are a helpful culinary assistant. Introduce the following recipes: " + recipes_text + ". Keep it brief and friendly.")
            resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
            reply = resp.content
        elif intent == IntentType.GENERATE_MEAL_PLAN and state.get("meal_plan"):
            sys_msg = SystemMessage(content="You are a helpful culinary assistant. The user asked for a meal plan. Confirm it has been generated briefly and kindly.")
            resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
            reply = resp.content
        elif state.get("tool_results"):
             # For QnA or other tools, let the LLM generate from tool_results
             context = "\n".join([str(r.model_dump()) for r in state.get("tool_results", [])])
             sys_msg = SystemMessage(content="You are a helpful culinary assistant. Answer the user's question based on the following tool results. Do not hallucinate:\n" + context)
             resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
             reply = resp.content
        else:
            sys_msg = SystemMessage(content="You are a culinary assistant. Answer the user's question directly or ask for clarification. Do not invent recipe names.")
            resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
            reply = resp.content

        return {"reply_text": reply, "intent": intent}

    async def save_conversation_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Saves the conversation to the database."""
        memory_service: MemoryService = config["configurable"]["memory_service"]
        session_id = state["session_id"]
        user_message = state["user_message"]
        reply_text = state.get("reply_text", "")
        intent = state.get("intent", IntentType.UNKNOWN)

        parsed_entities = {
            "ingredients": state.get("parsed_ingredients", []),
            "meal_type": state.get("meal_type"),
            "days": state.get("days"),
            "intent": intent.value if isinstance(intent, IntentType) else intent,
            "tools_called": state.get("tools_called", []),
            "retrieval_strategy": state.get("retrieval_strategy")
        }

        # Save conversation using MemoryService
        await memory_service.save_turn(
            session_id=session_id,
            user_message=user_message,
            assistant_message=reply_text,
            intent=intent.value if isinstance(intent, IntentType) else intent,
            parsed_entities=parsed_entities
        )
        return {}


    # DEPRECATED NODES below (preserved for easy rollback)

    async def intent_and_entity_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """DEPRECATED - Refactored into AgentDecision schema and AgentNode."""
        return {}

    async def database_retrieval_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """DEPRECATED - Refactored into search_recipes tool."""
        return {}

    async def vector_retrieval_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """DEPRECATED - Refactored into search_recipes tool."""
        return {}

    async def candidate_merge_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """DEPRECATED - Refactored into search_recipes tool."""
        return {}

    async def candidate_normalization_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """DEPRECATED - Refactored into search_recipes tool. Preserved for Phase 11 testing."""
        from app.schemas.retrieval import RetrievedRecipe
        import uuid
        recipe_repo = config["configurable"]["recipe_repo"]

        sql_recipes = state.get("db_candidates", []) or []
        vector_results = state.get("vector_candidates", []) or []

        sql_ids = {str(r.id): ("sql", 0.0) for r in sql_recipes}
        vector_ids = {getattr(v, "recipe_id", str(v)): ("vector", getattr(v, "similarity_score", 0.0)) for v in vector_results}



        merged_ids = {}
        all_ids = set(sql_ids.keys()) | set(vector_ids.keys())
        for rid in all_ids:
            in_sql = rid in sql_ids
            in_vec = rid in vector_ids
            if in_sql and in_vec:
                merged_ids[rid] = ("hybrid", vector_ids[rid][1])
            elif in_vec:
                merged_ids[rid] = ("vector", vector_ids[rid][1])
            else:
                merged_ids[rid] = ("sql", 0.0)

        uuids = []
        for rid in merged_ids:
            try:
                uuids.append(uuid.UUID(rid))
            except ValueError:
                pass

        resolved_recipes = await recipe_repo.get_recipes_by_ids(uuids)

        normalized = []
        for r in resolved_recipes:
            rid_str = str(r.id)
            if rid_str in merged_ids:
                source, score = merged_ids[rid_str]
                normalized.append(RetrievedRecipe(recipe=r, retrieval_source=source, similarity_score=score))

        sources = {"hybrid": [], "vector": [], "sql": []}
        for rid, (source, _) in merged_ids.items():
            if source == "hybrid":
                sources["hybrid"].append(rid)
                sources["sql"].append(rid)
                sources["vector"].append(rid)
            elif source == "vector":
                sources["vector"].append(rid)
            elif source == "sql":
                sources["sql"].append(rid)

        strategy = state.get("retrieval_strategy", "hybrid")

        return {
            "normalized_candidates": normalized,
            "candidate_sources": sources,
            "retrieval_strategy": strategy
        }

    async def ranking_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """DEPRECATED - Refactored into search_recipes tool."""
        return {}

    async def meal_planner_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """DEPRECATED - Refactored into generate_meal_plan tool."""
        return {}
