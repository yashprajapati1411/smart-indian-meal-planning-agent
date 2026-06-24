import asyncio
import os
import sys
from sqlalchemy import text
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

# Ensure project root is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import AsyncSessionLocal
from app.models.database import Recipe, Ingredient, RecipeIngredient, NutritionData

async def verify_database():
    print("=========================================")
    print(" Database Verification Audit")
    print("=========================================")

    async with AsyncSessionLocal() as db_session:
        # Total counts
        recipes_count = await db_session.scalar(select(text("COUNT(id) FROM recipes")))
        ingredients_count = await db_session.scalar(select(text("COUNT(id) FROM ingredients")))
        recipe_ingredients_count = await db_session.scalar(select(text("COUNT(id) FROM recipe_ingredients")))
        nutrition_count = await db_session.scalar(select(text("COUNT(id) FROM nutrition_data")))

        print(f"Total Recipes:            {recipes_count}")
        print(f"Total Ingredients:        {ingredients_count}")
        print(f"Total Recipe_Ingredients: {recipe_ingredients_count}")
        print(f"Total Nutrition Rows:     {nutrition_count}")

        # Duplicates
        duplicate_recipes_query = """
        SELECT name, COUNT(id) FROM recipes GROUP BY name HAVING COUNT(id) > 1
        """
        duplicates_result = await db_session.execute(text(duplicate_recipes_query))
        duplicates = duplicates_result.all()
        print(f"Duplicate Recipes:        {len(duplicates)}")

        # Orphan ingredients
        orphan_query = """
        SELECT COUNT(id) FROM ingredients WHERE id NOT IN (SELECT ingredient_id FROM recipe_ingredients)
        """
        orphans_count = await db_session.scalar(text(orphan_query))
        print(f"Orphan Ingredients:       {orphans_count}")

        # Broken foreign keys (RecipeIngredients pointing to invalid recipe or ingredient)
        broken_fk_recipe = await db_session.scalar(text("""
            SELECT COUNT(id) FROM recipe_ingredients
            WHERE recipe_id NOT IN (SELECT id FROM recipes)
        """))
        broken_fk_ingredient = await db_session.scalar(text("""
            SELECT COUNT(id) FROM recipe_ingredients
            WHERE ingredient_id NOT IN (SELECT id FROM ingredients)
        """))
        print(f"Broken Foreign Keys:      {broken_fk_recipe + broken_fk_ingredient}")

        # Missing data in Recipes
        missing_names = await db_session.scalar(text("SELECT COUNT(id) FROM recipes WHERE name IS NULL OR name = ''"))
        missing_instructions = await db_session.scalar(text("SELECT COUNT(id) FROM recipes WHERE instructions IS NULL OR instructions = ''"))
        missing_images = await db_session.scalar(text("SELECT COUNT(id) FROM recipes WHERE image_url IS NULL OR image_url = ''"))

        print(f"Missing Names:            {missing_names}")
        print(f"Missing Instructions:     {missing_instructions}")
        print(f"Missing Images:           {missing_images}")

        # Published count
        published_count = await db_session.scalar(text("SELECT COUNT(id) FROM recipes WHERE is_published = TRUE"))
        print(f"Published Recipes:        {published_count}")

    print("=========================================\n")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(verify_database())
