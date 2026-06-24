"""
Zero-Downtime ChromaDB Reindex Script.
Supports full reindexing into a new temporary collection when configuration changes,
followed by verification and a safe switchover by updating .env.
Retains the old collection for rollback.
"""
import asyncio
import sys
import time
import logging
import datetime
import os
import re
sys.path.insert(0, ".")

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.future import select

from app.core.config import settings
from app.repositories.recipe import RecipeRepository
from app.models.database import Recipe
from app.services.embeddings import EmbeddingService
from app.db.chroma import get_chroma_client
from app.services.index_sync import IndexSyncService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

BATCH_SIZE = 50       # Texts per embed call

def update_env_active_version(new_version: str):
    """Updates the CHROMADB_ACTIVE_COLLECTION_VERSION in .env file."""
    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
    if not os.path.exists(env_path):
        logger.warning(f".env file not found at {env_path}. Cannot update active version.")
        return

    with open(env_path, "r") as f:
        content = f.read()

    # Regex to find and replace CHROMADB_ACTIVE_COLLECTION_VERSION
    pattern = r"CHROMADB_ACTIVE_COLLECTION_VERSION=.*"
    if re.search(pattern, content):
        new_content = re.sub(pattern, f"CHROMADB_ACTIVE_COLLECTION_VERSION={new_version}", content)
    else:
        new_content = content + f"\nCHROMADB_ACTIVE_COLLECTION_VERSION={new_version}\n"

    with open(env_path, "w") as f:
        f.write(new_content)
    logger.info(f"Updated .env with CHROMADB_ACTIVE_COLLECTION_VERSION={new_version}")

async def main():
    print("=" * 60)
    print(" ChromaDB Bulk Reindex (Zero-Downtime)")
    print("=" * 60)

    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session_factory() as db:
        recipe_repo = RecipeRepository(db)

        # Get expected recipe count
        result = await db.execute(select(Recipe).where(Recipe.is_published.is_(True)))
        expected_recipes = result.scalars().all()
        expected_count = len(expected_recipes)
        logger.info(f"Expected published recipes in DB: {expected_count}")

        emb_service = EmbeddingService()
        chroma = get_chroma_client()

        sync_service = IndexSyncService(
            chroma_client=chroma,
            embedding_service=emb_service,
            recipe_repo=recipe_repo,
        )

        requires_full = sync_service.requires_full_reindex()

        if requires_full:
            logger.info("Provider/Model/Version mismatch or empty collection detected. FULL REINDEX REQUIRED.")

            # Create a new version string
            timestamp_str = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
            new_version = f"v{timestamp_str}"
            new_col_name = f"{settings.CHROMADB_COLLECTION_NAME}_{new_version}"

            logger.info(f"Creating new temporary collection: {new_col_name}")

            temp_sync_service = IndexSyncService(
                chroma_client=chroma,
                embedding_service=emb_service,
                recipe_repo=recipe_repo,
                active_version=new_version
            )

            logger.info(f"Starting bulk reindex into {new_col_name} (batch_size={BATCH_SIZE})...")
            start = time.time()
            # Wrap in try-except to catch 429s or other errors and safely abort
            try:
                result = await temp_sync_service.bulk_reindex(mode="full", batch_size=BATCH_SIZE)
            except Exception as e:
                logger.error(f"Indexing failed: {e}. Aborting. The active collection remains untouched.")
                return

            elapsed = time.time() - start
            logger.info(f"Reindex complete in {elapsed:.1f}s ({elapsed/60:.1f}min)")

            # Verification Phase
            logger.info("Starting Verification Phase...")
            collection = chroma.get_collection(version=new_version)
            actual_count = collection.count()

            if actual_count != expected_count:
                logger.error(f"Verification FAILED: Expected {expected_count} vectors, found {actual_count}.")
                logger.error("The active collection remains untouched.")
                return

            # Duplicate and missing check
            # We can't easily check all IDs efficiently without getting them all, but we can sample
            sample = collection.peek(limit=5)
            if not sample["metadatas"]:
                logger.error("Verification FAILED: Metadata is missing.")
                return

            meta = sample["metadatas"][0]
            if meta.get("embedding_provider") != settings.EMBEDDING_PROVIDER:
                logger.error("Verification FAILED: Metadata embedding_provider mismatch.")
                return

            # Quick sanity query
            test_vec = emb_service.embed_query("paneer tikka")
            results = collection.query(query_embeddings=[test_vec], n_results=5)
            if not results["ids"] or not results["ids"][0]:
                logger.error("Verification FAILED: Semantic search returned no results.")
                return

            logger.info("Verification PASSED. All checks successful.")
            logger.info(f"Switching active collection to {new_version}...")

            update_env_active_version(new_version)
            logger.info("Zero-Downtime Reindex Complete! Restart the backend to apply the new active collection.")

        else:
            logger.info("No config mismatch detected. Running INCREMENTAL reindex on active collection.")
            start = time.time()
            result = await sync_service.bulk_reindex(mode="incremental", batch_size=BATCH_SIZE)
            elapsed = time.time() - start
            logger.info(f"Incremental sync complete in {elapsed:.1f}s. Upserted: {result['upserted']}, Deleted: {result['deleted']}")

    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
