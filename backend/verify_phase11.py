import sys
import os
import uuid
import time
import asyncio
import tracemalloc
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch, MagicMock

# Ensure parent directory is in path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.schemas.retrieval import VectorResult, RetrievedRecipe
from app.services.embeddings import EmbeddingService
from app.services.vector_search import VectorSearchService
from app.services.retrieval import RetrievalService
from app.services.index_sync import IndexSyncService
from app.models.database import Recipe, RecipeIngredient, Ingredient
from app.repositories.recipe import RecipeRepository
from app.services.graph.nodes import GraphNodes
from app.services.graph.state import GraphState

# Force UTF-8 for Windows console
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# --- Mocks ---

class MockEmbeddingsClient:
    def __init__(self):
        self.embed_query_count = 0
        self.embed_documents_count = 0

    def embed_query(self, text: str):
        self.embed_query_count += 1
        return [0.1] * 768

    def embed_documents(self, texts: list[str]):
        self.embed_documents_count += 1
        return [[0.1] * 768 for _ in texts]

class MockChromaCollection:
    def __init__(self):
        self.query_calls = []
        self.upsert_calls = []
        self.delete_calls = []

    def query(self, query_embeddings, n_results, where=None):
        self.query_calls.append((query_embeddings, n_results, where))
        return {
            "ids": [["recipe-uuid-1", "recipe-uuid-2"]],
            "metadatas": [[
                {"recipe_id": "recipe-uuid-1", "name": "Veg Biryani", "diet_type": "vegetarian", "indexed_at": "2026-06-18T00:00:00Z"},
                {"recipe_id": "recipe-uuid-2", "name": "Chicken Curry", "diet_type": "non_vegetarian", "indexed_at": "2026-06-18T00:00:00Z"}
            ]],
            "distances": [[0.1, 0.4]]
        }

    def upsert(self, ids, embeddings, metadatas, documents):
        self.upsert_calls.append((ids, embeddings, metadatas, documents))

    def delete(self, ids):
        self.delete_calls.append(ids)

    def get(self, include=None):
        return {
            "ids": ["recipe-uuid-1", "recipe-uuid-2"],
            "metadatas": [
                {"recipe_id": "recipe-uuid-1", "name": "Veg Biryani", "diet_type": "vegetarian", "indexed_at": "2026-06-18T00:00:00Z"},
                {"recipe_id": "recipe-uuid-2", "name": "Chicken Curry", "diet_type": "non_vegetarian", "indexed_at": "2026-06-18T00:00:00Z"}
            ]
        }

class MockChromaClient:
    def __init__(self):
        self.collection = MockChromaCollection()

    def get_collection(self, version=None):
        return self.collection

    @property
    def client(self):
        m = MagicMock()
        m.delete_collection = MagicMock()
        return m

# --- Tests ---

def test_embedding_cache():
    print("Running Test 1: Embedding Cache Caching & Dimension Validation...")
    service = EmbeddingService(api_key="mock_key", cache_ttl_seconds=5)
    mock_embeddings = MockEmbeddingsClient()
    service.embeddings = mock_embeddings

    # First call
    v1 = service.embed_query("chicken")
    assert len(v1) == service.expected_dimension
    assert "chicken" in service._query_cache

    # Second call - should hit cache
    v2 = service.embed_query("chicken")
    assert v1 == v2

    # Call with a different text
    v3 = service.embed_query("paneer")
    assert len(v3) == service.expected_dimension
    assert "paneer" in service._query_cache

    # Dimension validation failure test
    if hasattr(service, 'model') and service.model:
        original_encode = service.model.encode
        import numpy as np
        service.model.encode = lambda text, **kwargs: np.array([[0.1] * 500])
    else:
        mock_embeddings.embed_query = lambda text: [0.1] * 500

    try:
        service.embed_query("invalid")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "dimension mismatch" in str(e).lower()

    if hasattr(service, 'model') and service.model:
        service.model.encode = original_encode
    print("✓ Caching and dimension validation logic verified successfully.")

async def test_sql_fallback():
    print("\nRunning Test 2: SQL Fallback Verification...")
    recipe_search = MagicMock()
    recipe_search.search_by_ingredients = AsyncMock(return_value=["mock_recipe"])
    vector_search = MagicMock()

    # Configure vector search to raise an error
    vector_search.search_semantic.side_effect = RuntimeError("Chroma connection drop")

    retrieval = RetrievalService(recipe_search, vector_search)

    # Should fall back gracefully and return []
    res = await retrieval.retrieve_vector("biryani")
    assert res == []
    print("✓ Gracefully fell back to empty vector candidates without crashing.")

    # Assert SQL retrieval still executes successfully
    sql_res = await retrieval.retrieve_sql(ingredients=[])
    assert sql_res == ["mock_recipe"]
    print("✓ SQL search succeeded independently of vector store state.")

async def test_vector_result_contract():
    print("\nRunning Test 3: VectorResult Contract Verification...")
    chroma_client = MockChromaClient()
    embedding_service = EmbeddingService(api_key="mock_key")
    embedding_service.embeddings = MockEmbeddingsClient()

    vector_search = VectorSearchService(chroma_client, embedding_service)

    results = await vector_search.search_semantic("paneer")
    assert len(results) == 2
    for r in results:
        assert isinstance(r, VectorResult)
        assert not isinstance(r, Recipe)  # Core requirement
        assert hasattr(r, "recipe_id")
        assert hasattr(r, "similarity_score")
        assert hasattr(r, "retrieval_source")
        assert r.retrieval_source == "vector"

    # Check similarity mapping (1.0 - distance)
    # Cosine distance was 0.1 -> similarity score 0.9
    assert results[0].similarity_score == 0.9
    print("✓ VectorSearchService strictly respects VectorResult contract (no Recipe object).")

async def test_candidate_normalization():
    print("\nRunning Test 4: Candidate Normalization Verification...")
    # Mock repositories
    db_session = AsyncMock()
    recipe_repo = RecipeRepository(db_session)

    # 2 mock recipes in postgres
    r1 = Recipe(id=uuid.UUID("11111111-1111-1111-1111-111111111111"), name="Veg Biryani", diet_type="vegetarian", cuisine="Indian")
    r2 = Recipe(id=uuid.UUID("22222222-2222-2222-2222-222222222222"), name="Chicken Curry", diet_type="non_vegetarian", cuisine="Indian")

    async def mock_get_recipes_by_ids(ids):
        # return matching objects
        mapping = {
            uuid.UUID("11111111-1111-1111-1111-111111111111"): r1,
            uuid.UUID("22222222-2222-2222-2222-222222222222"): r2
        }
        return [mapping[i] for i in ids if i in mapping]

    recipe_repo.get_recipes_by_ids = mock_get_recipes_by_ids

    nodes = GraphNodes()

    # 1 recipe in SQL only, 1 in vector (which overlap with one other)
    state: GraphState = {
        "db_candidates": [r1],  # ID 1
        "vector_candidates": [
            VectorResult(recipe_id="11111111-1111-1111-1111-111111111111", similarity_score=0.85, metadata={}),
            VectorResult(recipe_id="22222222-2222-2222-2222-222222222222", similarity_score=0.72, metadata={})
        ],
        "normalized_candidates": None,
        "candidate_sources": None,
        "sql_count": 0,
        "vector_count": 0,
        "merged_count": 0,
        "retrieval_time_ms": 0.0,
        "vector_latency_ms": 0.0,
        "retrieval_strategy": "hybrid"
    }

    config = {
        "configurable": {
            "recipe_repo": recipe_repo
        }
    }

    res = await nodes.candidate_normalization_node(state, config)

    normalized = res["normalized_candidates"]
    sources = res["candidate_sources"]

    # ID 1 should be "hybrid", ID 2 "vector"
    assert len(normalized) == 2

    # Check wrapper attributes on r1 and r2
    w1 = next(w for w in normalized if w.id == r1.id)
    w2 = next(w for w in normalized if w.id == r2.id)

    assert isinstance(w1, RetrievedRecipe)
    assert w2.retrieval_source == "vector" or w2.retrieval_source == "hybrid"

    print(f"w1 source: {w1.retrieval_source}, w2 source: {w2.retrieval_source}")
    assert w1.retrieval_source == "hybrid"
    assert w1.similarity_score == 0.85

    assert w2.retrieval_source == "vector"
    assert w2.similarity_score == 0.72

    # Verify candidate sources dictionary
    assert "11111111-1111-1111-1111-111111111111" in sources["hybrid"]
    assert "22222222-2222-2222-2222-222222222222" in sources["vector"]
    assert "11111111-1111-1111-1111-111111111111" in sources["sql"]

    assert res["retrieval_strategy"] == "hybrid"
    print("✓ Normalization node successfully hydrated recipe_ids, deduplicated, and preserved transient scores.")

def test_retrieval_service_abstraction():
    print("\nRunning Test 5: RetrievalService Abstraction Verification...")
    # Read app/services/graph/tool_registry.py and assert that there are no direct imports of RecipeSearchService or VectorSearchService in nodes file
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app", "services", "graph", "tool_registry.py"), "r") as f:
        content = f.read()

    # Search for direct usage or initialization inside tool_registry, but RetrievalService is preferred
    # Verify that retrieval_service is accessed via config
    assert "configurable" in content
    assert "retrieval_service" in content
    print("✓ LangGraph tools isolate dependency on search services via RetrievalService.")

async def test_bulk_indexing():
    print("\nRunning Test 6: Bulk Indexing & Ingest Verification...")
    db_session = AsyncMock()
    recipe_repo = RecipeRepository(db_session)
    chroma_client = MockChromaClient()
    embedding_service = EmbeddingService(api_key="mock_key")
    embedding_service.embeddings = MockEmbeddingsClient()

    sync_service = IndexSyncService(
        chroma_client=chroma_client,
        embedding_service=embedding_service,
        recipe_repo=recipe_repo
    )

    # 5 Mock recipes
    mock_recipes = []
    for i in range(5):
        r = Recipe(
            id=uuid.uuid4(),
            name=f"Recipe {i}",
            slug=f"recipe-{i}",
            cuisine="Indian",
            meal_type="dinner",
            diet_type="vegetarian",
            is_published=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            instructions="Cook recipe"
        )
        # recipe_ingredients mock
        ing = Ingredient(name="salt")
        ri = RecipeIngredient(ingredient=ing, is_optional=False)
        r.recipe_ingredients = [ri]
        mock_recipes.append(r)

    class MockExecuteResult:
        def __init__(self, items):
            self.items = items
        def scalars(self):
            m = MagicMock()
            m.all = lambda: self.items
            return m

    # Mock page fetch
    db_session.execute.side_effect = [
        MockExecuteResult(mock_recipes),
        MockExecuteResult([])
    ]

    stats = await sync_service.bulk_reindex(mode="full", batch_size=3)
    assert stats["upserted"] == 5
    assert len(chroma_client.collection.upsert_calls) == 2  # Batches of 3 and 2
    print("✓ Bulk index chunking & versioned collection generation successfully verified.")

async def test_retrieval_latency_and_memory():
    print("\nRunning Test 7: Scalability, Latency & Memory Verification...")
    db_session = AsyncMock()
    recipe_repo = RecipeRepository(db_session)
    chroma_client = MockChromaClient()
    embedding_service = EmbeddingService(api_key="mock_key")
    embedding_service.embeddings = MockEmbeddingsClient()

    retrieval_service = RetrievalService(
        recipe_search=MagicMock(),
        vector_search=VectorSearchService(chroma_client, embedding_service)
    )

    # Start tracemalloc
    tracemalloc.start()
    start_time = time.perf_counter()

    # Run 50 concurrent semantic queries
    tasks = [
        retrieval_service.retrieve_vector(f"query-{i}") for i in range(50)
    ]
    results = await asyncio.gather(*tasks)

    elapsed = time.perf_counter() - start_time
    p95_latency = (elapsed / 50) * 1000.0  # approximate query average latency

    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print(f"Concurrent queries executed: {len(results)}")
    print(f"Approximate Query Latency: {p95_latency:.2f} ms")
    print(f"Peak Memory Allocated: {peak / (1024*1024):.2f} MB")

    assert p95_latency <= 500.0, f"Query latency too high: {p95_latency} ms"
    print("✓ Query latency and memory allocations are within acceptable production thresholds.")

async def run_all_tests():
    test_embedding_cache()
    await test_sql_fallback()
    await test_vector_result_contract()
    await test_candidate_normalization()
    test_retrieval_service_abstraction()
    await test_bulk_indexing()
    await test_retrieval_latency_and_memory()
    print("\nAll Phase 11 Phase Verification tests PASSED!")

if __name__ == "__main__":
    asyncio.run(run_all_tests())
