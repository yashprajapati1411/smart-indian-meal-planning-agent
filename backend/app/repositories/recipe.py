from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app.models.database import Recipe, RecipeIngredient, NutritionData
from app.repositories.base import BaseRepository


# Valid sort_by values and their corresponding ORDER BY clauses
_SORT_MAP = {
    "newest": Recipe.created_at.desc(),
    "cooking_time": Recipe.cooking_time_min.asc(),
    "name": Recipe.name.asc(),
}


class RecipeRepository(BaseRepository[Recipe]):
    """
    Repository for Recipe entity operations.
    All session commits are the caller's responsibility.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(Recipe, db_session)

    # ------------------------------------------------------------------
    # Existing methods — updated with publication checks and where()
    # ------------------------------------------------------------------

    async def get_recipe_with_details(self, recipe_id: UUID) -> Recipe | None:
        """
        Retrieves a published recipe with its full ingredient list and
        nutritional data eager-loaded via selectinload.
        Returns None if the recipe does not exist or is not published.
        """
        query = (
            select(Recipe)
            .where(
                Recipe.id == recipe_id,
                Recipe.is_published.is_(True),
            )
            .options(
                selectinload(Recipe.recipe_ingredients).selectinload(
                    RecipeIngredient.ingredient
                ),
                selectinload(Recipe.nutrition),
            )
        )
        result = await self.db.execute(query)
        return result.scalars().first()

    async def get_by_slug(self, slug: str) -> Recipe | None:
        """
        Retrieves a published recipe by its unique URL slug.
        Returns None if the slug does not exist or the recipe is unpublished.
        """
        query = select(Recipe).where(
            Recipe.slug == slug,
            Recipe.is_published.is_(True),
        )
        result = await self.db.execute(query)
        return result.scalars().first()

    async def get_recipes_by_ids(self, recipe_ids: list[UUID]) -> list[Recipe]:
        """
        Bulk-fetches recipe rows matching an input list of UUIDs.
        Eager-loads nutrition and recipe_ingredients relationships.
        Returns an empty list if recipe_ids is empty.
        Preserves the original ordering of recipe_ids.
        """
        if not recipe_ids:
            return []
        query = (
            select(Recipe)
            .where(Recipe.id.in_(recipe_ids))
            .options(
                selectinload(Recipe.nutrition),
                selectinload(Recipe.recipe_ingredients).selectinload(
                    RecipeIngredient.ingredient
                ),
            )
        )
        result = await self.db.execute(query)
        recipes = list(result.scalars().all())
        recipe_map = {r.id: r for r in recipes}
        return [recipe_map[rid] for rid in recipe_ids if rid in recipe_map]

    # ------------------------------------------------------------------
    # New methods
    # ------------------------------------------------------------------

    async def get_by_id(self, recipe_id: UUID) -> Recipe | None:
        """
        Retrieves a Recipe by primary key UUID.
        Does NOT eager-load relationships — use get_recipe_with_details() for that.
        Returns None if not found.
        """
        return await self.get(recipe_id)

    async def search_recipes(
        self,
        name: str | None = None,
        cuisine: str | None = None,
        diet_type: str | None = None,
        meal_type: str | None = None,
        max_cooking_time: int | None = None,
        ingredient_names: list[str] | None = None,
        sort_by: str = "newest",
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[Recipe], int]:
        """
        Multi-filter recipe search with offset pagination and sorting.

        All filter parameters are optional and ANDed together.
        Only published recipes (is_published=True) are returned.

        Filters:
            name            ILIKE '%name%' on recipes.name (ignored if blank)
            cuisine         ILIKE '%cuisine%' on recipes.cuisine (ignored if blank)
            diet_type       Exact enum match on recipes.diet_type
            meal_type       Exact enum match on recipes.meal_type
            max_cooking_time  cooking_time_min <= max_cooking_time

        Sorting (sort_by):
            'newest'        ORDER BY created_at DESC  (default)
            'cooking_time'  ORDER BY cooking_time_min ASC
            'name'          ORDER BY name ASC

        Pagination:
            skip    Number of rows to skip (offset)
            limit   Maximum rows to return (capped at 100, default 20)
        """
        limit = min(limit, 100)
        order_clause = _SORT_MAP.get(sort_by, Recipe.created_at.desc())

        stmt = select(Recipe).where(Recipe.is_published.is_(True))

        if name and name.strip():
            stmt = stmt.where(Recipe.name.ilike(f"%{name}%"))
        if cuisine and cuisine.strip():
            stmt = stmt.where(Recipe.cuisine.ilike(f"%{cuisine}%"))
        if diet_type is not None:
            stmt = stmt.where(Recipe.diet_type == diet_type)
        if meal_type is not None:
            stmt = stmt.where(Recipe.meal_type == meal_type)
        if max_cooking_time is not None:
            stmt = stmt.where(Recipe.cooking_time_min <= max_cooking_time)

        if ingredient_names:
            from app.models.database import RecipeIngredient, Ingredient
            from sqlalchemy import or_, func, case

            unique_names = list(set([n.strip().lower() for n in ingredient_names if n.strip()]))
            ilike_conditions = [Ingredient.name.ilike(f"%{n}%") for n in unique_names]

            if ilike_conditions:
                stmt = stmt.join(Recipe.recipe_ingredients).join(RecipeIngredient.ingredient)
                stmt = stmt.where(or_(*ilike_conditions))
                stmt = stmt.group_by(Recipe.id)

                term_matches = []
                for n in unique_names:
                    has_term = func.max(case((Ingredient.name.ilike(f"%{n}%"), 1), else_=0))
                    term_matches.append(has_term)

                match_count = sum(term_matches).label('match_count')
                stmt = stmt.order_by(match_count.desc(), order_clause)
        else:
            stmt = stmt.order_by(order_clause)

        from sqlalchemy import func
        count_stmt = select(func.count()).select_from(stmt.with_only_columns(Recipe.id).order_by(None).subquery())
        count_result = await self.db.execute(count_stmt)
        total_count = count_result.scalar_one()

        stmt = stmt.offset(skip).limit(limit)

        result = await self.db.execute(stmt)
        return list(result.scalars().all()), total_count

    async def filter_by_cuisine(
        self, cuisine: str, skip: int = 0, limit: int = 20
    ) -> list[Recipe]:
        """
        Returns published recipes matching a cuisine string (ILIKE partial match).
        Ordered by created_at DESC. Supports offset pagination.
        Limit is capped at 100.
        """
        limit = min(limit, 100)
        stmt = (
            select(Recipe)
            .where(
                Recipe.is_published.is_(True),
                Recipe.cuisine.ilike(f"%{cuisine}%"),
            )
            .order_by(Recipe.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def filter_by_diet(
        self, diet_type: str, skip: int = 0, limit: int = 20
    ) -> list[Recipe]:
        """
        Returns published recipes matching a specific diet_type enum value.
        Ordered by created_at DESC. Supports offset pagination.
        Limit is capped at 100.

        Valid diet_type values: vegetarian, non_vegetarian, vegan, eggetarian
        """
        limit = min(limit, 100)
        stmt = (
            select(Recipe)
            .where(
                Recipe.is_published.is_(True),
                Recipe.diet_type == diet_type,
            )
            .order_by(Recipe.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
