import argparse
import asyncio
import sys
import os
from uuid import UUID

# Ensure parent directory is in path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.db.session import AsyncSessionLocal
from app.db.chroma import get_chroma_client
from app.services.embeddings import EmbeddingService
from app.services.index_sync import IndexSyncService
from app.repositories.recipe import RecipeRepository

async def main():
    parser = argparse.ArgumentParser(description="ChromaDB Indexing CLI for Recipes")
    parser.add_argument(
        "--mode",
        choices=["full", "incremental", "sync", "delete", "dry-run"],
        default="incremental",
        help="Indexing mode to run."
    )
    parser.add_argument(
        "--recipe-id",
        type=str,
        help="Recipe UUID (required for 'sync' and 'delete' modes)."
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Batch size for generating embeddings."
    )
    args = parser.parse_args()

    # Resolve arguments
    mode = args.mode
    batch_size = args.batch_size
    recipe_id = None
    if args.recipe_id:
        try:
            recipe_id = UUID(args.recipe_id)
        except ValueError:
            print(f"Error: Invalid recipe UUID '{args.recipe_id}'")
            sys.exit(1)

    if mode in ["sync", "delete"] and not recipe_id:
        print(f"Error: --recipe-id is required for mode '{mode}'")
        sys.exit(1)

    print(f"Initializing Indexing CLI (Mode: {mode})...")

    async with AsyncSessionLocal() as db_session:
        # Construct services
        chroma_client = get_chroma_client()
        embedding_service = EmbeddingService()
        recipe_repo = RecipeRepository(db_session)
        index_sync = IndexSyncService(
            chroma_client=chroma_client,
            embedding_service=embedding_service,
            recipe_repo=recipe_repo
        )

        if mode == "sync":
            print(f"Syncing recipe: {recipe_id}...")
            await index_sync.sync_recipe(recipe_id)
            print("Done.")
        elif mode == "delete":
            print(f"Deleting recipe: {recipe_id}...")
            await index_sync.delete_recipe(recipe_id)
            print("Done.")
        elif mode == "dry-run":
            print("Running dry-run reindex...")
            stats = await index_sync.bulk_reindex(mode="incremental", batch_size=batch_size, dry_run=True)
            print(f"Dry-run stats: {stats}")
        elif mode == "full":
            print("Running full reindex...")
            stats = await index_sync.bulk_reindex(mode="full", batch_size=batch_size, dry_run=False)
            print(f"Full reindex stats: {stats}")
        elif mode == "incremental":
            print("Running incremental reindex...")
            stats = await index_sync.bulk_reindex(mode="incremental", batch_size=batch_size, dry_run=False)
            print(f"Incremental reindex stats: {stats}")

if __name__ == "__main__":
    asyncio.run(main())
