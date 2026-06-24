import asyncio
import os
import sys

# Ensure project root is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import AsyncSessionLocal
from app.ingestion.importers.recipe_importer import RecipeImporter
from app.ingestion.loaders.csv_loader import CsvLoader
from app.ingestion.parsers.indian_food_parser import IndianFoodParser
from app.ingestion.normalizers.ingredient_normalizer import IngredientNormalizer

DATASET_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "dataset",
    "Cleaned_Indian_Food_Dataset.csv"
)

class HeadCsvLoader(CsvLoader):
    """Loads only the first 5 records."""
    def load(self, source_path: str):
        count = 0
        for row in super().load(source_path):
            if count >= 5:
                break
            count += 1
            yield row

async def smoke_test():
    print("=========================================")
    print(" Smoke Test: First 5 Records")
    print("=========================================")

    async with AsyncSessionLocal() as db_session:
        normalizer = IngredientNormalizer(db_session)
        loader = HeadCsvLoader()
        parser = IndianFoodParser(normalizer=normalizer)
        importer = RecipeImporter(db_session=db_session, normalizer=normalizer, batch_size=5)

        # Let's manually parse and print one to see exactly what we got
        print("\n--- Manual Parser Check (Record 1) ---")
        iterator = loader.load(DATASET_PATH)
        row = next(iterator)
        parsed = parser.parse(row)
        print(f"Name:         {parsed.name}")
        print(f"Instructions: {parsed.instructions[:50]}...")
        print(f"Diet Type:    {parsed.diet_type}")
        print(f"Meal Type:    {parsed.meal_type}")
        print(f"Ingredients:  {[i.name for i in parsed.ingredients[:3]]}")

        # Now import 5 records, rollback at end to leave DB clean
        print("\n--- DB Insertion Check (5 Records) ---")
        # Re-init loader for the full 5 records
        loader = HeadCsvLoader()

        # We wrap in a transaction and rollback at the end
        async with db_session.begin():
            stats = await importer.import_dataset(
                loader=loader,
                parser=parser,
                source_path=DATASET_PATH
            )
            print(f"Inserted: {stats.successful_recipes}")
            print(f"Failed: {stats.skipped_malformed}")

            # Rollback to keep database clean for the full seed
            await db_session.rollback()
            print("Smoke test rolled back successfully. No constraints violated.")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(smoke_test())
