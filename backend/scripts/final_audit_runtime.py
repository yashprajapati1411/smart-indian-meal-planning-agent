import asyncio
import uuid
import sys
from app.services.retrieval import RetrievalService
from app.services.ranking import RankingService
from app.services.embeddings import EmbeddingService
from app.services.recipe_search import RecipeSearchService
from app.services.vector_search import VectorSearchService
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.repositories.recipe import RecipeRepository
from app.repositories.ingredient import IngredientRepository
from app.services.ingredient_parser import IngredientParserService
from app.models.database import Preference
from app.db.chroma import ChromaDBClient
from app.services.nutrition import NutritionService

async def run_audit():
    print("Initializing Services...")
    async with AsyncSessionLocal() as db:
        recipe_repo = RecipeRepository(db)
        ingredient_repo = IngredientRepository(db)
        parser = IngredientParserService(ingredient_repo)
        sql_search = RecipeSearchService(recipe_repo, ingredient_repo)
        embeddings = EmbeddingService(api_key=settings.GEMINI_API_KEY)
        chroma_client = ChromaDBClient()
        vector_search = VectorSearchService(chroma_client, embeddings)
        retrieval_service = RetrievalService(sql_search, vector_search)
        nutrition_service = NutritionService()
        ranking_service = RankingService(nutrition_service)

        queries_hybrid = [
            "paneer onion tomato",
            "healthy breakfast",
            "coconut milk curry",
            "high protein vegetarian",
            "quick dinner",
            "spicy chicken curry"
        ]

        queries_semantic = [
            "comfort food",
            "diabetic friendly breakfast",
            "festive sweet",
            "protein rich vegetarian dinner",
            "light summer curry"
        ]

        mock_user = uuid.uuid4()
        preferences = Preference(
            user_id=mock_user,
            diet_type=None,
            favorite_cuisines=[],
            allergies=[],
            disliked_ingredients=[]
        )

        async def execute_queries(queries, label=""):
            for q in queries:
                print(f"\n--- Query: {q} ---")
                parsed = await parser.parse(q, [])
                sql_recipes = await retrieval_service.retrieve_sql(
                    ingredients=parsed,
                    meal_type=None,
                    preferences=preferences,
                    limit=20
                )
                vector_results = await retrieval_service.retrieve_vector(
                    query=q,
                    limit=20
                )

                sql_ids = {str(r.id): ("sql", 0.0) for r in sql_recipes}
                vector_ids = {str(v.recipe_id): ("vector", v.similarity_score) for v in vector_results}

                merged_ids = {}
                all_ids = set(sql_ids.keys()) | set(vector_ids.keys())
                for rid in all_ids:
                    if rid in sql_ids and rid in vector_ids:
                        merged_ids[rid] = ("hybrid", vector_ids[rid][1])
                    elif rid in sql_ids:
                        merged_ids[rid] = sql_ids[rid]
                    else:
                        merged_ids[rid] = vector_ids[rid]

                print(f"SQL Candidates: {len(sql_ids)}")
                print(f"Vector Candidates: {len(vector_ids)}")
                print(f"Merged Candidates: {len(merged_ids)}")

                if not merged_ids:
                    print("Top 10 Ranked Results: NONE")
                    continue

                uuids = [uuid.UUID(rid) for rid in merged_ids.keys()]
                resolved = await recipe_repo.get_recipes_by_ids(uuids)
                ranked = ranking_service.rank(resolved, parsed, preferences)

                print(f"Top 10 Ranked Results:")
                for i, recipe in enumerate(ranked[:10]):
                    source, similarity = merged_ids.get(str(recipe.recipe_id), ("unknown", 0.0))
                    print(f" {i+1}. {recipe.name} (Score: {recipe.match_score:.4f} | Source: {source} | Vector Sim: {similarity:.4f})")

        print("\n================== HYBRID RETRIEVAL VALIDATION ==================")
        await execute_queries(queries_hybrid, "Hybrid")

        print("\n================== SEMANTIC RETRIEVAL VALIDATION ==================")
        await execute_queries(queries_semantic, "Semantic")

        print("\n================== EMBEDDING VERIFICATION ==================")
        print(f"Provider: {settings.EMBEDDING_PROVIDER}")
        print(f"Model: {settings.EMBEDDING_MODEL}")
        print(f"Dimension: {embeddings.expected_dimension}")
        print(f"Version: {settings.EMBEDDING_VERSION}")
        print(f"Collection: {settings.CHROMA_COLLECTION_NAME}")

        collection = vector_search.client.get_collection(settings.CHROMA_COLLECTION_NAME)
        print(f"Total Vectors: {collection.count()}")
        print(f"Expected 5938, Got {collection.count()}")

        print("\nAudit Complete.")

if __name__ == "__main__":
    asyncio.run(run_audit())
