import logging
from typing import List, Optional
from app.models.database import Recipe, Preference
from app.schemas.retrieval import VectorResult
from app.services.recipe_search import RecipeSearchService
from app.services.vector_search import VectorSearchService
from app.services.types import NormalizedIngredient

logger = logging.getLogger(__name__)

class RetrievalService:
    """
    Coordinates relational (SQL) and semantic (Vector Store) retrieval engines.
    LangGraph nodes communicate with retrieval engines solely through this service.
    """
    def __init__(
        self,
        recipe_search: RecipeSearchService,
        vector_search: VectorSearchService
    ):
        self._sql = recipe_search
        self._vector = vector_search

    async def retrieve_sql(
        self,
        ingredients: List[NormalizedIngredient],
        meal_type: Optional[str] = None,
        preferences: Optional[Preference] = None,
        limit: int = 20
    ) -> List[Recipe]:
        """
        Retrieves complete Recipe objects from SQL based on ingredients.
        """
        try:
            return await self._sql.search_by_ingredients(
                ingredients=ingredients,
                preferences=preferences,
                meal_type=meal_type,
                limit=limit
            )
        except Exception as e:
            logger.error(f"SQL candidate retrieval failed: {e}")
            return []

    async def retrieve_vector(
        self,
        query: str,
        meal_type: Optional[str] = None,
        diet_type: Optional[str] = None,
        limit: int = 20
    ) -> List[VectorResult]:
        """
        Retrieves lightweight VectorResult objects from ChromaDB.
        Gracefully falls back to empty candidates on connection failures or other issues.
        """
        try:
            return await self._vector.search_semantic(
                query=query,
                meal_type=meal_type,
                diet_type=diet_type,
                limit=limit
            )
        except Exception as e:
            logger.warning(f"Vector search failed. Falling back gracefully. Error: {e}")
            return []
