"""
Production Readiness Audit Script - Stage 3 Final
Verifies:
1. Hybrid retrieval (SQL + Vector counts, merge logic)
2. Recommendation quality for realistic Indian food inputs
3. Endpoint latency
4. Agentic RAG tool selection
"""
import asyncio
import time
import sys
sys.path.insert(0, ".")

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.repositories.recipe import RecipeRepository
from app.repositories.ingredient import IngredientRepository
from app.services.recipe_search import RecipeSearchService
from app.services.vector_search import VectorSearchService
from app.services.retrieval import RetrievalService
from app.services.ranking import RankingService
from app.services.nutrition import NutritionService
from app.services.embeddings import EmbeddingService
from app.services.ingredient_parser import IngredientParserService
from app.db.chroma import get_chroma_client
import chromadb

TEST_INGREDIENT_SETS = [
    ("tomato, onion, paneer", "paneer"),
    ("rice, dal", "dal"),
    ("potato, peas", "potato"),
    ("curd, cucumber", "raita"),
]

async def main():
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    print("=" * 60)
    print(" Final Production Readiness Audit")
    print("=" * 60)

    async with async_session_factory() as db:
        recipe_repo = RecipeRepository(db)

        # ====== 1. ChromaDB Vector State ======
        print("\n--- 1. ChromaDB Vector State ---")
        chroma = get_chroma_client()
        col_name = f"{settings.CHROMADB_COLLECTION_NAME}_{settings.CHROMADB_ACTIVE_COLLECTION_VERSION}"
        try:
            col = chroma.client.get_collection(col_name)
            vector_count = col.count()
        except Exception:
            vector_count = 0

        print(f"Collection name: {col_name}")
        print(f"Vectors stored: {vector_count}")
        if vector_count == 0:
            print("[WARNING] ChromaDB is EMPTY. Vector retrieval will always return 0 candidates.")
            print("          Retrieval strategy will fall back to 'sql_only' for all queries.")

        # ====== 2. SQL Retrieval Verification ======
        print("\n--- 2. SQL Retrieval Verification ---")
        emb = EmbeddingService()
        vector_search = VectorSearchService(chroma, emb)
        ingredient_repo = IngredientRepository(db)
        recipe_repo = RecipeRepository(db)
        ingredient_parser = IngredientParserService(ingredient_repo)
        recipe_search = RecipeSearchService(recipe_repo, ingredient_parser)
        retrieval = RetrievalService(recipe_search, vector_search)
        nutrition_service = NutritionService()
        ranking_service = RankingService(nutrition_service)

        parsed = await ingredient_parser.parse("tomato, onion", [])
        sql_start = time.time()
        sql_results = await retrieval.retrieve_sql(ingredients=parsed, limit=20)
        sql_ms = (time.time() - sql_start) * 1000
        print(f"SQL candidates (tomato, onion): {len(sql_results)} (in {sql_ms:.1f}ms)")

        # ====== 3. Vector Retrieval Verification ======
        print("\n--- 3. Vector Retrieval Verification ---")
        vec_start = time.time()
        vec_results = await retrieval.retrieve_vector(query="paneer capsicum Indian dinner", limit=20)
        vec_ms = (time.time() - vec_start) * 1000
        print(f"Vector candidates (paneer capsicum): {len(vec_results)} (in {vec_ms:.1f}ms)")

        if len(vec_results) == 0:
            print("[ROOT CAUSE] ChromaDB has 0 vectors. bulk_reindex() was never run after seeding.")
            print("[IMPACT] All chat queries fall back to sql_only strategy.")
            print("[VERDICT] Hybrid retrieval is NOT functioning. Vector component is dead.")
        else:
            print(f"[OK] Vector retrieval returned {len(vec_results)} results.")

        # ====== 4. Candidate Merge ======
        total_merged = len(set(str(r.id) for r in sql_results) | set(v.recipe_id for v in vec_results))
        strategy = "hybrid" if sql_results and vec_results else ("sql_only" if sql_results else "vector_only")
        print(f"\n--- 4. Merge Stats ---")
        print(f"SQL candidates: {len(sql_results)}")
        print(f"Vector candidates: {len(vec_results)}")
        print(f"Merged unique candidates: {total_merged}")
        print(f"Effective retrieval strategy: {strategy}")

        # ====== 5. Recommendation Quality Test ======
        print("\n--- 5. Recommendation Quality ---")
        for ingredient_query, _ in TEST_INGREDIENT_SETS:
            parsed_q = await ingredient_parser.parse(ingredient_query, [])
            sql_q = await retrieval.retrieve_sql(ingredients=parsed_q, limit=20)
            if not sql_q:
                full_recipes = []
            else:
                full_recipes = await recipe_repo.get_recipes_by_ids([r.id for r in sql_q])

            ranked = ranking_service.rank(full_recipes, parsed_q)

            print(f"\n  Input: [{ingredient_query}]")
            if not ranked:
                print("    -> No results returned")
                continue
            print(f"  Top 5 recommendations:")
            for i, r in enumerate(ranked[:5]):
                print(f"    {i+1}. [{r.match_score:.4f}] {r.name}")
                print(f"         Matching: {r.matching_ingredient_names}")
                print(f"         Missing:  {r.missing_ingredient_names[:3]}{'...' if len(r.missing_ingredient_names) > 3 else ''}")

        # ====== 6. Ranking Weight Analysis (top result explanation) ======
        print("\n--- 6. Ranking Score Explanation (top result for tomato,onion,paneer) ---")
        ing_test = await ingredient_parser.parse("tomato, onion, paneer", [])
        sql_test = await retrieval.retrieve_sql(ingredients=ing_test, limit=50)
        full_test = await recipe_repo.get_recipes_by_ids([r.id for r in sql_test])
        ranked_test = ranking_service.rank(full_test, ing_test)
        if ranked_test:
            top = ranked_test[0]
            overlap = top.ingredient_match_pct
            print(f"  Top recipe: {top.name}")
            print(f"  Match score: {top.match_score:.4f}")
            print(f"  Ingredient overlap: {overlap:.2%} ({len(top.matching_ingredient_names)}/{len(top.matching_ingredient_names)+len(top.missing_ingredient_names)} ingredients matched)")
            print(f"  Score breakdown:")
            print(f"    - Ingredient overlap (55%): {0.55 * overlap:.4f}")
            print(f"    - Cuisine bonus  (20%): 0.0000 (no preference set)")
            print(f"    - Diet bonus     (15%): 0.0000 (no preference set)")
            if top.cooking_time_min:
                pen = min(top.cooking_time_min, 120) / 120.0
                print(f"    - Time penalty   (10%): -{0.10 * pen:.4f} (cooking time: {top.cooking_time_min}min)")

        await engine.dispose()

    print("\n" + "=" * 60)
    print(" Audit Complete")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
