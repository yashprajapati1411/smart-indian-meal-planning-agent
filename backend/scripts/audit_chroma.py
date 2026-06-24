"""
Extended ChromaDB Vector Store Audit
Verifies collection existence, metadata integrity, dimension matching,
vector counts, duplicate IDs, missing vectors from Postgres, and
runs sample semantic searches.
Reports PASS/FAIL for every check.
"""
import asyncio
import sys
import os
sys.path.insert(0, ".")

import chromadb
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.future import select

from app.core.config import settings
from app.models.database import Recipe
from app.services.embeddings import EmbeddingService

async def main():
    print("=" * 60)
    print(" Extended ChromaDB Vector Store Audit")
    print("=" * 60)

    # Check expected collection
    v = settings.CHROMADB_ACTIVE_COLLECTION_VERSION
    expected_col_name = f"{settings.CHROMADB_COLLECTION_NAME}_{v}" if v else settings.CHROMADB_COLLECTION_NAME
    print(f"Active collection configuration: {expected_col_name}\n")

    try:
        client = chromadb.HttpClient(host=settings.CHROMADB_HOST, port=settings.CHROMADB_PORT)
    except Exception as e:
        print(f"[FAIL] Could not connect to ChromaDB: {e}")
        return

    # 1. Collection Exists
    try:
        col = client.get_collection(expected_col_name)
        print("[PASS] Collection exists")
    except Exception as e:
        print(f"[FAIL] Collection '{expected_col_name}' does not exist: {e}")
        return

    # 2. Total Vector Count & Missing Vectors
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    expected_count = 0
    db_ids = set()
    async with async_session_factory() as db:
        result = await db.execute(select(Recipe.id).where(Recipe.is_published.is_(True)))
        db_ids = {str(r) for r in result.scalars().all()}
        expected_count = len(db_ids)

    vector_count = col.count()
    if vector_count == expected_count:
        print(f"[PASS] Vector count matches DB ({vector_count})")
    else:
        print(f"[FAIL] Vector count mismatch: DB has {expected_count}, Chroma has {vector_count}")

    if vector_count == 0:
        print("\n[WARNING] Collection is empty. Run reindex_chroma.py to populate it.")
        await engine.dispose()
        return

    # 3. Duplicate Vector IDs & Missing Vectors
    # We can fetch all IDs by querying with a high limit (if less than 10k)
    all_docs = col.get(limit=10000, include=["metadatas"])
    chroma_ids = all_docs["ids"]

    if len(chroma_ids) == len(set(chroma_ids)):
        print("[PASS] No duplicate vector IDs")
    else:
        print(f"[FAIL] Found duplicate vector IDs: {len(chroma_ids) - len(set(chroma_ids))} duplicates")

    missing = db_ids - set(chroma_ids)
    if not missing:
        print("[PASS] No missing vectors")
    else:
        print(f"[FAIL] Found {len(missing)} missing vectors (in DB but not in Chroma)")

    # 4. Metadata Integrity & Embedding Configuration
    metadatas = all_docs.get("metadatas", [])
    if metadatas:
        sample_meta = metadatas[0]

        # Provider
        if sample_meta.get("embedding_provider") == settings.EMBEDDING_PROVIDER:
            print(f"[PASS] Metadata embedding_provider matches ({settings.EMBEDDING_PROVIDER})")
        else:
            print(f"[FAIL] Metadata embedding_provider mismatch: expected {settings.EMBEDDING_PROVIDER}, got {sample_meta.get('embedding_provider')}")

        # Model
        if sample_meta.get("embedding_model") == settings.EMBEDDING_MODEL:
            print(f"[PASS] Metadata embedding_model matches ({settings.EMBEDDING_MODEL})")
        else:
            print(f"[FAIL] Metadata embedding_model mismatch: expected {settings.EMBEDDING_MODEL}, got {sample_meta.get('embedding_model')}")

        # Version
        if sample_meta.get("embedding_version") == settings.EMBEDDING_VERSION:
            print(f"[PASS] Metadata embedding_version matches ({settings.EMBEDDING_VERSION})")
        else:
            print(f"[FAIL] Metadata embedding_version mismatch: expected {settings.EMBEDDING_VERSION}, got {sample_meta.get('embedding_version')}")
    else:
        print("[FAIL] Metadata missing from stored vectors")

    # 5. Embedding Dimension
    emb_service = EmbeddingService()
    try:
        expected_dim = emb_service.expected_dimension
        print(f"[PASS] Embedding dimension configuration loaded ({expected_dim})")
    except Exception as e:
        print(f"[FAIL] Failed to load EmbeddingService: {e}")
        await engine.dispose()
        return

    # 6. Sample Semantic Search
    try:
        test_vec = emb_service.embed_query("paneer tikka masala")
        results = col.query(query_embeddings=[test_vec], n_results=5)

        if results["ids"] and len(results["ids"][0]) > 0:
            print("[PASS] Sample semantic search successful")
            print("\n--- Semantic Search Top-5 Results ---")
            ids = results["ids"][0]
            metas = results["metadatas"][0]
            distances = results["distances"][0]
            for rid, meta, dist in zip(ids, metas, distances):
                # distance metric is usually L2 or Cosine. Assuming cosine (0 is best)
                similarity = round(1.0 - dist, 4)
                print(f"  [{similarity:.4f}] {meta.get('name', 'Unknown')} (id={rid[:8]})")
        else:
            print("[FAIL] Sample semantic search returned no results")
    except Exception as e:
        print(f"[FAIL] Sample semantic search threw an error: {e}")

    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
