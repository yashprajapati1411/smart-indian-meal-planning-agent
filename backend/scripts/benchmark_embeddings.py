"""
Benchmark script for the local embedding implementation.
Measures model load time, embedding throughput, latency, and memory usage.
"""
import asyncio
import time
import sys
import tracemalloc
sys.path.insert(0, ".")

from app.core.config import settings
from app.services.embeddings import EmbeddingService
from app.services.recipe_search import RecipeSearchService
from app.services.vector_search import VectorSearchService
from app.services.retrieval import RetrievalService
from app.services.ingredient_parser import IngredientParserService
from app.repositories.recipe import RecipeRepository
from app.repositories.ingredient import IngredientRepository
from app.db.chroma import get_chroma_client

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

async def main():
    print("=" * 60)
    print(" Embedding & Retrieval Benchmark")
    print("=" * 60)

    tracemalloc.start()

    # 1. Model Load Time
    print("\n--- 1. Model Load Time ---")
    start = time.time()
    emb_service = EmbeddingService()
    load_time = time.time() - start
    print(f"EmbeddingService initialization (with warmup): {load_time:.3f}s")

    current_mem, peak_mem = tracemalloc.get_traced_memory()
    print(f"Peak RAM usage during load: {peak_mem / 10**6:.2f} MB")

    # 2. Embedding Throughput
    print("\n--- 2. Embedding Throughput (recipes/sec) ---")
    # Generate some dummy recipe texts
    dummy_recipes = [
        f"Recipe Name: Test Recipe {i}\nCuisine: Indian\nMeal Type: Dinner\nIngredients: Paneer, Onion, Tomato\nInstructions: Cook well."
        for i in range(100)
    ]

    start = time.time()
    emb_service.generate_embeddings(dummy_recipes)
    throughput_time = time.time() - start
    throughput = len(dummy_recipes) / throughput_time
    print(f"Encoded 100 recipes in {throughput_time:.3f}s")
    print(f"Throughput: {throughput:.1f} recipes/sec")

    # 3. Query Embedding Latency
    print("\n--- 3. Query Embedding Latency ---")
    # clear cache first just in case
    emb_service._query_cache.clear()

    start = time.time()
    for _ in range(10):
        emb_service.embed_query("paneer tikka masala")
        emb_service._query_cache.clear() # clear to avoid caching
    query_latency = (time.time() - start) / 10 * 1000
    print(f"Average query embedding latency: {query_latency:.2f} ms")

    # Connect to DB and Chroma for Retrieval Benchmarks
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    chroma = get_chroma_client()

    async with async_session_factory() as db:
        recipe_repo = RecipeRepository(db)
        ingredient_repo = IngredientRepository(db)

        vector_search = VectorSearchService(chroma, emb_service)
        ingredient_parser = IngredientParserService(ingredient_repo)
        recipe_search = RecipeSearchService(recipe_repo, ingredient_parser)
        retrieval = RetrievalService(recipe_search, vector_search)

        # 4. Vector Search Latency
        print("\n--- 4. Vector Search Latency ---")
        start = time.time()
        for _ in range(5):
            await retrieval.retrieve_vector(query="spicy paneer dinner", limit=20)
        vec_latency = (time.time() - start) / 5 * 1000
        print(f"Average Vector Search Latency: {vec_latency:.2f} ms")

        # 5. Hybrid Retrieval Latency
        print("\n--- 5. Hybrid Retrieval Latency ---")
        parsed_ingredients = await ingredient_parser.parse("paneer, onion", [])
        start = time.time()
        for _ in range(5):
            # simulate a hybrid flow
            sql_res = await retrieval.retrieve_sql(ingredients=parsed_ingredients, limit=20)
            vec_res = await retrieval.retrieve_vector(query="spicy paneer dinner", limit=20)
        hybrid_latency = (time.time() - start) / 5 * 1000
        print(f"Average Hybrid Retrieval Latency (SQL + Vector): {hybrid_latency:.2f} ms")

    await engine.dispose()
    tracemalloc.stop()

    print("\n" + "=" * 60)
    print(" Benchmark Complete")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
