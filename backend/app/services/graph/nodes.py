import json
from typing import Dict, Any, cast
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables.config import RunnableConfig
from pydantic import BaseModel, Field
from app.services.graph.state import GraphState
from app.services.session import SessionService
from app.services.memory import MemoryService
from app.services.ingredient_parser import IngredientParserService
from app.services.graph.tools import execute_recommendation_tool, execute_meal_planner_tool
from app.schemas.conversation import IntentType
from app.services.recipe_search import RecipeSearchService
from app.services.ranking import RankingService
from app.services.meal_planner import MealPlannerService
import os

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

    async def recommendation_node(self, state: GraphState, config: RunnableConfig) -> Dict[str, Any]:
        """Executes the Recommendation Tool."""
        recipe_search = config["configurable"]["recipe_search"]
        ranking_service = config["configurable"]["ranking_service"]
        recipes = await execute_recommendation_tool(
            ingredients=state["parsed_ingredients"],
            meal_type=state["meal_type"],
            preferences=state["preferences"],
            recipe_search=recipe_search,
            ranking_service=ranking_service
        )
        return {"recommendations": recipes}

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
        
        return {}
