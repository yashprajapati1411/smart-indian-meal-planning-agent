import uuid
from typing import List, Dict, Any, Callable, Optional
from langchain_core.runnables.config import RunnableConfig

from app.schemas.agent import (
    ToolResultPayload,
    RecipeSearchResult,
    MealPlanResult,
    RecipeDetailResult,
    ConversationContextResult,
)
from app.schemas.recommendation import RecommendationResponse
from app.schemas.retrieval import RetrievedRecipe
from app.services.retrieval import RetrievalService
from app.services.ranking import RankingService
from app.repositories.recipe import RecipeRepository
from app.services.ingredient_parser import IngredientParserService
from app.services.meal_planner import MealPlannerService
from app.services.memory import MemoryService
from app.services.nutrition import NutritionService


class ToolRegistry:
    """
    Central registry mapping tool names to async executor functions.
    This class is COMPLETELY STATELESS. All services are retrieved from RunnableConfig.
    """
    def __init__(self):
        self._tools: Dict[str, Callable] = {}
        self._schemas: List[dict] = []

    def register(self, name: str, fn: Callable, schema: dict) -> None:
        self._tools[name] = fn
        self._schemas.append(schema)

    def get_tool(self, name: str) -> Callable:
        if name not in self._tools:
            raise ValueError(f"Tool {name} not found")
        return self._tools[name]

    def list_tools(self) -> List[str]:
        return list(self._tools.keys())

    def get_tool_schemas(self) -> List[dict]:
        return self._schemas


# --- Tool Implementations ---

async def search_recipes(args: Dict[str, Any], config: RunnableConfig) -> ToolResultPayload:
    ingredients = args.get("ingredients", [])
    meal_type = args.get("meal_type")

    retrieval_service: RetrievalService = config["configurable"]["retrieval_service"]
    ingredient_parser: IngredientParserService = config["configurable"]["ingredient_parser"]
    recipe_repo: RecipeRepository = config["configurable"]["recipe_repo"]
    ranking_service: RankingService = config["configurable"]["ranking_service"]

    # preferences are accessed directly from state/config if we pass them, but here we can
    # extract from config if needed. Let's assume preferences are in config["configurable"]["preferences"]
    preferences = config["configurable"].get("preferences")
    query = args.get("query", "")
    if not query and ingredients:
        query = ", ".join(ingredients)

    raw_text = ", ".join(ingredients) if ingredients else ""
    normalized = await ingredient_parser.parse(raw_text, [])

    # Step 1: Retrieval
    sql_recipes = []
    vector_results = []
    if normalized:
        sql_recipes = await retrieval_service.retrieve_sql(
            ingredients=normalized,
            meal_type=meal_type,
            preferences=preferences,
            limit=20
        )

    diet_type = preferences.diet_type if preferences else None
    if query:
        vector_results = await retrieval_service.retrieve_vector(
            query=query,
            meal_type=meal_type,
            diet_type=diet_type,
            limit=20
        )

    # Apply threshold if SQL recipes are empty to prevent hallucinations
    if not sql_recipes and vector_results:
        vector_results = [v for v in vector_results if getattr(v, "similarity_score", 0.0) >= 0.75]

    # Step 2: Normalization
    sql_ids = {str(r.id): ("sql", 0.0) for r in sql_recipes}
    vector_ids = {str(v.recipe_id): ("vector", v.similarity_score) for v in vector_results}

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

    retrieved_recipes = []
    for r in resolved_recipes:
        rid_str = str(r.id)
        source, score = merged_ids[rid_str]
        retrieved_recipes.append(RetrievedRecipe(recipe=r, retrieval_source=source, similarity_score=score))

    # Strategy
    strategy = "hybrid"
    if not vector_results and sql_recipes:
        strategy = "sql_only"
    elif not sql_recipes and vector_results:
        strategy = "vector_only"
    elif not sql_recipes and not vector_results:
        strategy = "memory_fallback" # Or graceful, will be handled by node if empty

    # Step 3: Ranking
    pure_recipes = [c.recipe if hasattr(c, "recipe") else c for c in retrieved_recipes]
    ranked = ranking_service.rank(
        recipes=pure_recipes,
        available_ingredients=normalized,
        preferences=preferences
    )

    # Step 4: Format
    recommendations = []
    for r in ranked[:5]:
        recommendations.append(RecommendationResponse(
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

    return RecipeSearchResult(
        recommendations=recommendations,
        sql_count=len(sql_recipes),
        vector_count=len(vector_results),
        merged_count=len(resolved_recipes),
        retrieval_strategy=strategy
    )


async def generate_meal_plan(args: Dict[str, Any], config: RunnableConfig) -> ToolResultPayload:
    days = args.get("days", 1)
    ingredients = args.get("ingredients", [])
    meal_type = args.get("meal_type")

    meal_planner: MealPlannerService = config["configurable"]["meal_planner"]
    user_id = config["configurable"].get("user_id")

    slots = ["breakfast", "lunch", "dinner"]
    if meal_type:
        slots = [meal_type.lower()]

    meal_plan_response = await meal_planner.generate_meal_plan(
        user_id=user_id,
        days=days,
        slots=slots,
        available_ingredients=ingredients
    )
    return MealPlanResult(meal_plan=meal_plan_response)


async def get_recipe_details(args: Dict[str, Any], config: RunnableConfig) -> ToolResultPayload:
    slug = args.get("slug")
    recipe_id = args.get("recipe_id")

    recipe_repo: RecipeRepository = config["configurable"]["recipe_repo"]
    nutrition_service = config["configurable"].get("nutrition_service", NutritionService())

    recipe = None
    if slug:
        recipe = await recipe_repo.get_by_slug(slug)
    elif recipe_id:
        try:
            recipe = await recipe_repo.get(uuid.UUID(recipe_id))
        except ValueError:
            pass

    if not recipe:
        return RecipeDetailResult(found=False, ingredients=[])

    ingredients = [ri.ingredient.name for ri in recipe.recipe_ingredients if ri.ingredient and ri.ingredient.name]
    summary = nutrition_service.extract_summary(recipe)

    return RecipeDetailResult(
        recipe_id=str(recipe.id),
        name=recipe.name,
        cuisine=recipe.cuisine,
        diet_type=recipe.diet_type,
        cooking_time_min=recipe.cooking_time_min,
        ingredients=ingredients,
        nutrition_summary=summary,
        found=True
    )


async def search_recipes_by_query(args: Dict[str, Any], config: RunnableConfig) -> ToolResultPayload:
    query = args.get("query", "")
    meal_type = args.get("meal_type")
    limit = args.get("limit", 10)

    retrieval_service: RetrievalService = config["configurable"]["retrieval_service"]
    recipe_repo: RecipeRepository = config["configurable"]["recipe_repo"]
    ranking_service: RankingService = config["configurable"]["ranking_service"]
    preferences = config["configurable"].get("preferences")

    diet_type = preferences.diet_type if preferences else None

    vector_results = await retrieval_service.retrieve_vector(
        query=query,
        meal_type=meal_type,
        diet_type=diet_type,
        limit=limit
    )

    uuids = []
    for v in vector_results:
        try:
            uuids.append(uuid.UUID(v.recipe_id))
        except ValueError:
            pass

    resolved_recipes = await recipe_repo.get_recipes_by_ids(uuids)

    ranked = ranking_service.rank(
        recipes=resolved_recipes,
        available_ingredients=[],
        preferences=preferences
    )

    recommendations = []
    for r in ranked[:5]:
        recommendations.append(RecommendationResponse(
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

    return RecipeSearchResult(
        recommendations=recommendations,
        sql_count=0,
        vector_count=len(vector_results),
        merged_count=len(resolved_recipes),
        retrieval_strategy="vector_only"
    )


async def get_conversation_context(args: Dict[str, Any], config: RunnableConfig) -> ToolResultPayload:
    session_id = args.get("session_id")
    if not session_id:
        return ConversationContextResult(
            ingredients=[],
            meal_type=None,
            days=None,
            last_intent=None,
            tools_called_history=[],
            recent_messages=[]
        )

    try:
        sid = uuid.UUID(session_id)
    except ValueError:
        return ConversationContextResult(ingredients=[], tools_called_history=[], recent_messages=[])

    memory_service: MemoryService = config["configurable"]["memory_service"]
    context = await memory_service.get_context(sid)

    recent_messages = []
    try:
        msgs = await memory_service.message_repo.get_recent_messages(sid, limit=10)
        recent_messages = [m.content for m in msgs]
    except Exception:
        pass

    return ConversationContextResult(
        ingredients=context.get("ingredients", []),
        meal_type=context.get("meal_type"),
        days=context.get("days"),
        last_intent=context.get("intent"),
        tools_called_history=context.get("tools_called", []),
        recent_messages=recent_messages
    )


def build_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()

    registry.register(
        name="search_recipes",
        fn=search_recipes,
        schema={
            "name": "search_recipes",
            "description": "Retrieve recipe candidates using hybrid SQL + vector search, then rank results.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ingredients": {"type": "array", "items": {"type": "string"}},
                    "meal_type": {"type": "string"},
                    "query": {"type": "string"}
                }
            }
        }
    )

    registry.register(
        name="generate_meal_plan",
        fn=generate_meal_plan,
        schema={
            "name": "generate_meal_plan",
            "description": "Generate a multi-day meal plan with shopping list.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer"},
                    "ingredients": {"type": "array", "items": {"type": "string"}},
                    "meal_type": {"type": "string"}
                },
                "required": ["days"]
            }
        }
    )

    registry.register(
        name="get_recipe_details",
        fn=get_recipe_details,
        schema={
            "name": "get_recipe_details",
            "description": "Fetch detailed information about a specific recipe by ID or slug.",
            "parameters": {
                "type": "object",
                "properties": {
                    "slug": {"type": "string"},
                    "recipe_id": {"type": "string"}
                }
            }
        }
    )

    registry.register(
        name="search_recipes_by_query",
        fn=search_recipes_by_query,
        schema={
            "name": "search_recipes_by_query",
            "description": "Semantic-only vector search for open-ended questions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "meal_type": {"type": "string"},
                    "limit": {"type": "integer"}
                },
                "required": ["query"]
            }
        }
    )

    registry.register(
        name="get_conversation_context",
        fn=get_conversation_context,
        schema={
            "name": "get_conversation_context",
            "description": "Retrieve recent conversation history for context-aware reasoning.",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"}
                },
                "required": ["session_id"]
            }
        }
    )

    return registry
