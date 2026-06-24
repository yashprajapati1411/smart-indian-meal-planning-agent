import asyncio
from app.db.session import AsyncSessionLocal
from app.repositories.ingredient import IngredientRepository
from app.repositories.recipe import RecipeRepository
from app.services.ingredient_parser import IngredientParserService
from app.services.recipe_search import RecipeSearchService

async def test_ingredient_search():
    async with AsyncSessionLocal() as session:
        ingredient_repo = IngredientRepository(session)
        recipe_repo = RecipeRepository(session)
        parser = IngredientParserService(ingredient_repo)
        search_service = RecipeSearchService(recipe_repo, parser)

        print("--- Testing Token Resolution ---")
        tokens = ["paneer", "cottage cheese", "indian cottage cheese", "chicken", "tomatoes"]

        for t in tokens:
            resolved = await parser._resolve_token(t)
            print(f"Token '{t}' resolved to: {resolved.name}")

        print("\n--- Testing E2E Search ---")
        for t in ["paneer", "chicken"]:
            parsed = await parser.parse(t, [])
            recipes = await search_service.search_by_ingredients(parsed)
            print(f"Search for '{t}' returned {len(recipes)} recipes.")
            if recipes:
                print(f"  Top recipe: {recipes[0].name}")

if __name__ == "__main__":
    asyncio.run(test_ingredient_search())
