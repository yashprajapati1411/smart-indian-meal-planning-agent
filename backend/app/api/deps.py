from typing import AsyncGenerator
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionLocal

from app.repositories.user import UserRepository
from app.repositories.preference import PreferenceRepository
from app.repositories.recipe import RecipeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.ingredient import IngredientRepository
from app.repositories.session import SessionRepository
from app.repositories.message import MessageRepository

from app.services.recipe_search import RecipeSearchService
from app.services.nutrition import NutritionService
from app.services.ranking import RankingService
from app.services.ingredient_parser import IngredientParserService
from app.services.shopping_list import ShoppingListService
from app.services.meal_planner import MealPlannerService
from app.services.session import SessionService
from app.services.memory import MemoryService
from app.services.conversational import ConversationalService
from app.db.chroma import get_chroma_client
from app.services.embeddings import EmbeddingService
from app.services.vector_search import VectorSearchService
from app.services.retrieval import RetrievalService
from app.services.index_sync import IndexSyncService

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session

# --- Repositories ---

def get_user_repository(db: AsyncSession = Depends(get_db)) -> UserRepository:
    return UserRepository(db)

def get_preference_repository(db: AsyncSession = Depends(get_db)) -> PreferenceRepository:
    return PreferenceRepository(db)

def get_recipe_repository(db: AsyncSession = Depends(get_db)) -> RecipeRepository:
    return RecipeRepository(db)

def get_feedback_repository(db: AsyncSession = Depends(get_db)) -> FeedbackRepository:
    return FeedbackRepository(db)

def get_ingredient_repository(db: AsyncSession = Depends(get_db)) -> IngredientRepository:
    return IngredientRepository(db)

def get_session_repository(db: AsyncSession = Depends(get_db)) -> SessionRepository:
    return SessionRepository(db)

def get_message_repository(db: AsyncSession = Depends(get_db)) -> MessageRepository:
    return MessageRepository(db)

# --- Services ---

def get_ingredient_parser_service(
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository)
) -> IngredientParserService:
    return IngredientParserService(ingredient_repo)

def get_nutrition_service() -> NutritionService:
    return NutritionService()

def get_ranking_service(
    nutrition_service: NutritionService = Depends(get_nutrition_service)
) -> RankingService:
    return RankingService(nutrition_service)

def get_recipe_search_service(
    recipe_repo: RecipeRepository = Depends(get_recipe_repository),
    ingredient_parser: IngredientParserService = Depends(get_ingredient_parser_service)
) -> RecipeSearchService:
    return RecipeSearchService(
        recipe_repo=recipe_repo,
        ingredient_parser=ingredient_parser
    )


def get_shopping_list_service() -> ShoppingListService:
    return ShoppingListService()


def get_meal_planner_service(
    recipe_search_service: RecipeSearchService = Depends(get_recipe_search_service),
    ranking_service: RankingService = Depends(get_ranking_service),
    shopping_list_service: ShoppingListService = Depends(get_shopping_list_service),
    preference_repo: PreferenceRepository = Depends(get_preference_repository)
) -> MealPlannerService:
    return MealPlannerService(
        recipe_search=recipe_search_service,
        ranking=ranking_service,
        shopping_list=shopping_list_service,
        preference_repo=preference_repo
    )


def get_session_service(
    session_repo: SessionRepository = Depends(get_session_repository)
) -> SessionService:
    return SessionService(session_repo)

def get_memory_service(
    message_repo: MessageRepository = Depends(get_message_repository)
) -> MemoryService:
    return MemoryService(message_repo)

def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()

def get_vector_search_service(
    chroma_client = Depends(get_chroma_client),
    embedding_service: EmbeddingService = Depends(get_embedding_service)
) -> VectorSearchService:
    return VectorSearchService(chroma_client, embedding_service)

def get_retrieval_service(
    recipe_search: RecipeSearchService = Depends(get_recipe_search_service),
    vector_search: VectorSearchService = Depends(get_vector_search_service)
) -> RetrievalService:
    return RetrievalService(recipe_search, vector_search)

def get_index_sync_service(
    chroma_client = Depends(get_chroma_client),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    recipe_repo: RecipeRepository = Depends(get_recipe_repository)
) -> IndexSyncService:
    return IndexSyncService(chroma_client, embedding_service, recipe_repo)

def get_conversational_service(
    ingredient_parser: IngredientParserService = Depends(get_ingredient_parser_service),
    preference_repo: PreferenceRepository = Depends(get_preference_repository),
    recipe_search: RecipeSearchService = Depends(get_recipe_search_service),
    ranking: RankingService = Depends(get_ranking_service),
    meal_planner: MealPlannerService = Depends(get_meal_planner_service),
    session_service: SessionService = Depends(get_session_service),
    memory_service: MemoryService = Depends(get_memory_service),
    retrieval_service: RetrievalService = Depends(get_retrieval_service),
    recipe_repo: RecipeRepository = Depends(get_recipe_repository)
) -> ConversationalService:
    return ConversationalService(
        ingredient_parser=ingredient_parser,
        preference_repo=preference_repo,
        recipe_search=recipe_search,
        ranking=ranking,
        meal_planner=meal_planner,
        session_service=session_service,
        memory_service=memory_service,
        retrieval_service=retrieval_service,
        recipe_repo=recipe_repo
    )
