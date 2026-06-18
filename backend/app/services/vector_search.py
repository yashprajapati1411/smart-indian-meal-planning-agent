from typing import List, Dict, Any, Optional
from app.db.chroma import ChromaDBClient
from app.services.embeddings import EmbeddingService
from app.schemas.retrieval import VectorResult
from app.core.config import settings

class VectorSearchService:
    """
    Handles semantic search against ChromaDB collections using EmbeddingService.
    Does NOT resolve Recipe ORM models. Returns lightweight VectorResult models.
    """
    def __init__(
        self,
        chroma_client: ChromaDBClient,
        embedding_service: EmbeddingService,
        active_version: Optional[str] = None
    ):
        self.chroma_client = chroma_client
        self.embedding_service = embedding_service
        self.active_version = active_version or settings.CHROMADB_ACTIVE_COLLECTION_VERSION

    async def search_semantic(
        self,
        query: str,
        meal_type: Optional[str] = None,
        diet_type: Optional[str] = None,
        limit: int = 20
    ) -> List[VectorResult]:
        """
        Queries ChromaDB using the query embedded via EmbeddingService.
        Applies metadata filters (diet_type, meal_type) to optimize retrieval.
        Converts cosine distances to similarity scores.
        """
        # Obtain collection based on the version
        collection = self.chroma_client.get_collection(version=self.active_version)

        # Build where filters
        filters = []
        if diet_type:
            filters.append({"diet_type": diet_type})
        if meal_type:
            filters.append({"meal_type": meal_type})

        where_filter = None
        if len(filters) == 1:
            where_filter = filters[0]
        elif len(filters) > 1:
            where_filter = {"$and": filters}

        # Embed query text
        query_vector = self.embedding_service.embed_query(query)

        # Execute blocking Chroma query
        results = collection.query(
            query_embeddings=[query_vector],
            n_results=limit,
            where=where_filter
        )

        vector_results = []
        if results and results.get("ids") and len(results["ids"]) > 0:
            ids = results["ids"][0]
            metadatas = results["metadatas"][0] if results.get("metadatas") else [{}] * len(ids)
            distances = results["distances"][0] if results.get("distances") else [0.0] * len(ids)

            for recipe_id, meta, dist in zip(ids, metadatas, distances):
                # Cosine similarity = 1.0 - Cosine distance
                similarity_score = 1.0 - dist
                vector_results.append(VectorResult(
                    recipe_id=recipe_id,
                    similarity_score=similarity_score,
                    retrieval_source="vector",
                    metadata=meta or {}
                ))

        return vector_results
