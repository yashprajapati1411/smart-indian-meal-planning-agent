import json
import time
from typing import Dict, Any, cast, List, Optional
from uuid import UUID
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage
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
import os
from app.services.graph.tools import execute_meal_planner_tool

class ExtractionSchema(BaseModel):
    intent: IntentType = Field(description="The intent of the user. Can be RECOMMEND_RECIPES, GENERATE_MEAL_PLAN, or UNKNOWN.")
    ingredients: list[str] = Field(description="List of raw ingredient names mentioned by the user.")
    meal_type: str | None = Field(None, description="The meal type mentioned (e.g., breakfast, lunch, dinner).")
    days: int | None = Field(None, description="The number of days for a meal plan.")

class GraphNodes:
    def __init__(self):
        # Initialize Gemini model once globally
        from app.core.config import settings
        api_key = settings.GOOGLE_API_KEY or settings.GEMINI_API_KEY or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "dummy"
        self.llm = ChatGoogleGenerativeAI(model="gemini-1.5-flash", google_api_key=api_key)
        self.extraction_llm = self.llm.with_structured_output(ExtractionSchema)

    async def load_session_state_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Loads historical context from MemoryService and merges it."""
        memory_service: MemoryService = config["configurable"]["memory_service"]
        session_id = state["session_id"]
        context = await memory_service.get_context(session_id)
        
        return {
            "parsed_ingredients": context.get("ingredients", []),
            "meal_type": context.get("meal_type"),
            "days": context.get("days"),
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

    async def intent_and_entity_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Extracts intent and entities using LLM, then normalizes ingredients."""
        ingredient_parser: IngredientParserService = config["configurable"]["ingredient_parser"]
        prompt = f"Analyze the following user message and extract the intent and entities.\nUser: {state['user_message']}"
        
        result: ExtractionSchema = await self.extraction_llm.ainvoke(prompt)
        
        raw_text_for_parser = " and ".join(result.ingredients) if result.ingredients else None
        parsed_ings = []
        if raw_text_for_parser:
            normalized = await ingredient_parser.parse(raw_text_for_parser, [])
            parsed_ings = [ing.name for ing in normalized]
            
        final_ingredients = parsed_ings if parsed_ings else state.get("parsed_ingredients", [])
        final_meal_type = result.meal_type if result.meal_type else state.get("meal_type")
        final_days = result.days if result.days else state.get("days")

        return {
            "intent": result.intent,
            "raw_ingredients": result.ingredients,
            "parsed_ingredients": final_ingredients,
            "meal_type": final_meal_type,
            "days": final_days
        }

    async def database_retrieval_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Loads SQL search candidates using RetrievalService."""
        retrieval_service: RetrievalService = config["configurable"]["retrieval_service"]
        ingredient_parser: IngredientParserService = config["configurable"]["ingredient_parser"]
        
        raw_text = ",".join(state["parsed_ingredients"]) if state.get("parsed_ingredients") else ""
        normalized = await ingredient_parser.parse(raw_text, [])

        recipes = await retrieval_service.retrieve_sql(
            ingredients=normalized,
            meal_type=state.get("meal_type"),
            preferences=state.get("preferences"),
            limit=20
        )
        return {"db_candidates": recipes}

    async def vector_retrieval_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Loads semantic search candidates from vector store using RetrievalService."""
        retrieval_service: RetrievalService = config["configurable"]["retrieval_service"]
        
        start_time = time.time()
        diet_type = state["preferences"].diet_type if state.get("preferences") else None
        
        vector_candidates = await retrieval_service.retrieve_vector(
            query=state["user_message"],
            meal_type=state.get("meal_type"),
            diet_type=diet_type,
            limit=20
        )
        
        latency = (time.time() - start_time) * 1000.0
        return {
            "vector_candidates": vector_candidates,
            "vector_latency_ms": latency
        }

    async def candidate_merge_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Merges SQL and Vector candidate lists and populates count metadata."""
        start_time = time.time()

        db_candidates = state.get("db_candidates") or []
        vector_candidates = state.get("vector_candidates") or []

        sql_count = len(db_candidates)
        vector_count = len(vector_candidates)
        
        retrieval_time_ms = (time.time() - start_time) * 1000.0

        return {
            "sql_count": sql_count,
            "vector_count": vector_count,
            "retrieval_time_ms": retrieval_time_ms
        }

    async def candidate_normalization_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Resolves recipe_ids, deduplicates, and preserves scores/sources from PostgreSQL."""
        recipe_repo: RecipeRepository = config["configurable"]["recipe_repo"]
        
        db_candidates = state.get("db_candidates") or []
        vector_candidates = state.get("vector_candidates") or []
        
        # Build maps of recipe_id to (source, score)
        sql_ids = {}
        for r in db_candidates:
            sql_ids[str(r.id)] = ("sql", 0.0)
            
        vector_ids = {}
        for v in vector_candidates:
            vector_ids[str(v.recipe_id)] = ("vector", v.similarity_score)
            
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
                
        # Batch load Recipes matching unique UUIDs
        uuids = []
        for rid in merged_ids:
            try:
                uuids.append(UUID(rid))
            except ValueError:
                pass
                
        resolved_recipes = await recipe_repo.get_recipes_by_ids(uuids)
        
        # Wrap Recipe models in RetrievedRecipe to avoid mutating ORM entities
        retrieved_recipes = []
        for r in resolved_recipes:
            rid_str = str(r.id)
            source, score = merged_ids[rid_str]
            retrieved_recipes.append(RetrievedRecipe(recipe=r, retrieval_source=source, similarity_score=score))
            
        strategy = "hybrid"
        if not vector_candidates and db_candidates:
            strategy = "sql_only"
        elif not db_candidates and vector_candidates:
            strategy = "vector_only"
            
        sql_list = [rid for rid, (src, _) in merged_ids.items() if src in ("sql", "hybrid")]
        vector_list = [rid for rid, (src, _) in merged_ids.items() if src in ("vector", "hybrid")]
        hybrid_list = [rid for rid, (src, _) in merged_ids.items() if src == "hybrid"]
        
        return {
            "normalized_candidates": retrieved_recipes,
            "candidate_sources": {
                "sql": sql_list,
                "vector": vector_list,
                "hybrid": hybrid_list
            },
            "merged_count": len(resolved_recipes),
            "retrieval_strategy": strategy
        }

    async def ranking_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Ranks normalized_candidates using RankingService."""
        ranking_service: RankingService = config["configurable"]["ranking_service"]
        ingredient_parser: IngredientParserService = config["configurable"]["ingredient_parser"]
        
        normalized_candidates = state.get("normalized_candidates") or []
        parsed_ings = state.get("parsed_ingredients") or []
        
        raw_text = ",".join(parsed_ings) if parsed_ings else ""
        normalized = await ingredient_parser.parse(raw_text, [])
        
        # Unwrap RetrievedRecipe wrappers to Recipe entities before ranking
        pure_recipes = [c.recipe if hasattr(c, "recipe") else c for c in normalized_candidates]
        
        ranked_recipes = ranking_service.rank(
            recipes=pure_recipes,
            available_ingredients=normalized,
            preferences=state.get("preferences")
        )
        
        responses = []
        for r in ranked_recipes[:5]:
            responses.append(RecommendationResponse(
                recipe_id=r.recipe_id,
                name=r.name,
                slug=r.slug,
                cuisine=r.cuisine,
                match_score=r.match_score,
                ingredient_match_pct=r.ingredient_match_pct,
                matching_ingredient_names=r.matching_ingredient_names,
                missing_ingredient_names=r.missing_ingredient_names,
                diet_type=r.diet_type,
                cooking_time_min=r.cooking_time_min,
                image_url=r.image_url,
                nutrition_summary=r.nutrition_summary
            ))
            
        return {"recommendations": responses}

    async def meal_planner_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Executes the Meal Planner Tool."""
        meal_planner = config["configurable"]["meal_planner"]
        meal_plan = await execute_meal_planner_tool(
            days=state["days"] or 1,
            ingredients=state["parsed_ingredients"],
            meal_type=state["meal_type"],
            user_id=state.get("user_id"),
            meal_planner=meal_planner
        )
        return {"meal_plan": meal_plan}

    async def response_generator_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Generates natural language response based on tool outputs."""
        intent = state.get("intent", IntentType.UNKNOWN)
        
        if intent == IntentType.RECOMMEND_RECIPES and state.get("recommendations"):
            recipes_text = ", ".join([r.name for r in state["recommendations"][:3]])
            sys_msg = SystemMessage(content="You are a helpful culinary assistant. The user asked for recipes. Provide a short, friendly response introducing the following recipes: " + recipes_text)
            resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
            reply = resp.content
        elif intent == IntentType.GENERATE_MEAL_PLAN and state.get("meal_plan"):
            sys_msg = SystemMessage(content="You are a helpful culinary assistant. The user asked for a meal plan. Provide a short, friendly response confirming their meal plan has been generated.")
            resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
            reply = resp.content
        else:
            sys_msg = SystemMessage(content="You are a culinary assistant. The user said something you couldn't fulfill directly. Politely ask them to clarify if they want recipe recommendations or a meal plan.")
            resp = await self.llm.ainvoke([sys_msg, HumanMessage(content=state["user_message"])])
            reply = resp.content

        return {"reply_text": reply}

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
            "intent": intent.value if isinstance(intent, IntentType) else intent
        }
        
        # Save conversation using MemoryService
        await memory_service.save_turn(
            session_id=session_id,
            user_message=user_message,
            assistant_message=reply_text,
            intent=intent.value if isinstance(intent, IntentType) else intent,
            parsed_entities=parsed_entities
        )
        
