import logging
from uuid import UUID
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.db.chroma import ChromaDBClient
from app.services.embeddings import EmbeddingService
from app.repositories.recipe import RecipeRepository
from app.models.database import Recipe, RecipeIngredient

logger = logging.getLogger(__name__)

class IndexSyncService:
    """
    Coordinates synchronization of recipe indices between PostgreSQL and ChromaDB.
    Supports full reindexing, incremental reindexing, single sync, deletes, and dry runs.
    """
    def __init__(
        self,
        chroma_client: ChromaDBClient,
        embedding_service: EmbeddingService,
        recipe_repo: RecipeRepository,
        model_name: Optional[str] = None,
        embedding_version: Optional[str] = None,
        active_version: Optional[str] = None
    ):
        self.chroma_client = chroma_client
        self.embedding_service = embedding_service
        self.recipe_repo = recipe_repo
        self.provider = settings.EMBEDDING_PROVIDER
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.embedding_version = embedding_version or settings.EMBEDDING_VERSION
        self.active_version = active_version or settings.CHROMADB_ACTIVE_COLLECTION_VERSION

    def compile_recipe_document(self, recipe: Recipe) -> str:
        """Compiles a recipe into a structured document text for vectorization."""
        ingredients_list = []
        if recipe.recipe_ingredients:
            for ri in recipe.recipe_ingredients:
                if ri.ingredient:
                    ingredients_list.append(ri.ingredient.name)
        ingredients_str = ", ".join(ingredients_list)

        return (
            f"Recipe Name: {recipe.name or ''}\n"
            f"Cuisine: {recipe.cuisine or ''}\n"
            f"Meal Type: {recipe.meal_type or ''}\n"
            f"Diet Type: {recipe.diet_type or ''}\n"
            f"Cooking Time: {recipe.cooking_time_min or 0} minutes\n"
            f"Ingredients: {ingredients_str}\n"
            f"Instructions: {recipe.instructions or ''}"
        )

    def _build_metadata(self, recipe: Recipe) -> Dict[str, Any]:
        """Creates metadata dictionary to store in ChromaDB."""
        ingredients_list = []
        if recipe.recipe_ingredients:
            for ri in recipe.recipe_ingredients:
                if ri.ingredient:
                    ingredients_list.append(ri.ingredient.name)
        ingredients_str = ", ".join(ingredients_list)

        return {
            "recipe_id": str(recipe.id),
            "name": recipe.name or "",
            "slug": recipe.slug or "",
            "cuisine": recipe.cuisine or "",
            "meal_type": recipe.meal_type or "any",
            "diet_type": recipe.diet_type or "vegetarian",
            "cooking_time_min": int(recipe.cooking_time_min) if recipe.cooking_time_min is not None else 0,
            "ingredient_names": ingredients_str,
            "embedding_provider": self.provider,
            "embedding_model": self.model_name,
            "embedding_dimension": self.embedding_service.expected_dimension,
            "embedding_version": self.embedding_version,
            "indexed_at": datetime.now(timezone.utc).isoformat()
        }

    def requires_full_reindex(self) -> bool:
        """
        Checks if the current configuration (provider, model, version) matches
        the metadata of the existing ChromaDB collection.
        Returns True if a mismatch is detected or if the collection is empty.
        """
        try:
            collection = self.chroma_client.get_collection(version=self.active_version)
            count = collection.count()
            if count == 0:
                return True

            # Fetch a sample vector to check metadata
            sample = collection.peek(limit=1)
            if not sample["metadatas"] or not sample["metadatas"][0]:
                return True

            meta = sample["metadatas"][0]
            if meta.get("embedding_provider") != self.provider:
                return True
            if meta.get("embedding_model") != self.model_name:
                return True
            if meta.get("embedding_version") != self.embedding_version:
                return True

            return False
        except Exception:
            return True

    async def sync_recipe(self, recipe_id: UUID) -> None:
        """
        Indexes or updates a single recipe by its UUID.
        Handles errors gracefully to avoid breaking relational db transactions.
        """
        try:
            recipe = await self.recipe_repo.get_recipe_with_details(recipe_id)
            if not recipe or not recipe.is_published:
                # If not found or not published, ensure it's removed from Chroma
                await self.delete_recipe(recipe_id)
                return

            doc = self.compile_recipe_document(recipe)
            embeddings = self.embedding_service.generate_embeddings([doc])
            metadata = self._build_metadata(recipe)

            collection = self.chroma_client.get_collection(version=self.active_version)
            collection.upsert(
                ids=[str(recipe.id)],
                embeddings=embeddings,
                metadatas=[metadata],
                documents=[doc]
            )
        except Exception as e:
            logger.warning(
                f"ChromaDB sync failed for recipe {recipe_id}. SQL transaction will proceed. "
                f"Error: {e}. A sync retry should be scheduled."
            )

    async def delete_recipe(self, recipe_id: UUID) -> None:
        """Deletes a recipe from ChromaDB by UUID."""
        try:
            collection = self.chroma_client.get_collection(version=self.active_version)
            collection.delete(ids=[str(recipe_id)])
        except Exception as e:
            logger.warning(f"ChromaDB delete failed for recipe {recipe_id}. Error: {e}")

    async def bulk_reindex(
        self,
        mode: str = "full",
        batch_size: int = 100,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Bulk indexes all published recipes.
        Modes:
          - 'full': Deletes existing collection version and indexes everything.
          - 'incremental': Indexes only new/updated recipes based on timestamp checks.
        """
        # 1. Fetch all published recipes with eager details
        skip = 0
        limit = 200
        all_recipes: List[Recipe] = []
        while True:
            stmt = (
                select(Recipe)
                .where(Recipe.is_published.is_(True))
                .options(
                    selectinload(Recipe.recipe_ingredients).selectinload(RecipeIngredient.ingredient)
                )
                .offset(skip)
                .limit(limit)
            )
            res = await self.recipe_repo.db.execute(stmt)
            batch = list(res.scalars().all())
            if not batch:
                break
            all_recipes.extend(batch)
            skip += limit

        logger.info(f"Loaded {len(all_recipes)} recipes from PostgreSQL.")

        # 2. Setup collection
        col_name = f"{settings.CHROMADB_COLLECTION_NAME}_{self.active_version}" if self.active_version else settings.CHROMADB_COLLECTION_NAME

        if mode == "full" and not dry_run:
            try:
                self.chroma_client.client.delete_collection(name=col_name)
            except Exception:
                pass
            self.chroma_client.get_collection(version=self.active_version)

        collection = self.chroma_client.get_collection(version=self.active_version)

        # Get existing index entries
        existing = collection.get(include=['metadatas'])
        indexed_map = {}
        if existing and existing.get("ids"):
            for rid, meta in zip(existing["ids"], existing["metadatas"] or []):
                indexed_map[rid] = meta.get("indexed_at") if meta else None

        # 3. Determine work items
        recipes_to_index = []
        upserted = 0
        deleted = 0
        skipped = 0

        # Incremental vs Full logic
        for recipe in all_recipes:
            rid_str = str(recipe.id)
            if mode == "incremental" and rid_str in indexed_map:
                indexed_at_str = indexed_map[rid_str]
                if indexed_at_str:
                    try:
                        indexed_at = datetime.fromisoformat(indexed_at_str.replace("Z", "+00:00"))
                        recipe_updated = recipe.updated_at
                        if recipe_updated.tzinfo is None:
                            recipe_updated = recipe_updated.replace(tzinfo=timezone.utc)

                        if recipe_updated <= indexed_at:
                            skipped += 1
                            continue
                    except Exception:
                        pass
            recipes_to_index.append(recipe)

        logger.info(f"Need to index {len(recipes_to_index)} recipes. Skipped {skipped}.")

        # 4. Perform chunked indexing
        for i in range(0, len(recipes_to_index), batch_size):
            chunk = recipes_to_index[i:i + batch_size]
            chunk_docs = [self.compile_recipe_document(r) for r in chunk]
            chunk_metas = [self._build_metadata(r) for r in chunk]
            chunk_ids = [str(r.id) for r in chunk]

            if not dry_run:
                embeddings = self.embedding_service.generate_embeddings(chunk_docs)
                collection.upsert(
                    ids=chunk_ids,
                    embeddings=embeddings,
                    metadatas=chunk_metas,
                    documents=chunk_docs
                )
            upserted += len(chunk)

        # 5. Handle cleanup of deleted/unpublished recipes
        if mode in ("incremental", "full"):
            db_recipe_ids = {str(r.id) for r in all_recipes}
            for indexed_id in indexed_map:
                if indexed_id not in db_recipe_ids:
                    if not dry_run:
                        collection.delete(ids=[indexed_id])
                    deleted += 1

        logger.info(f"Bulk index complete. Upserted: {upserted}, Deleted: {deleted}, Skipped: {skipped}")

        return {
            "upserted": upserted,
            "deleted": deleted,
            "skipped": skipped,
            "mode": mode,
            "dry_run": dry_run
        }
