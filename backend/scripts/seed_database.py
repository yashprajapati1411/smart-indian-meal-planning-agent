import asyncio
import os
import sys
import time
import json
import csv
import argparse
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.future import select

# Ensure project root is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import AsyncSessionLocal
from app.models.database import Recipe
from app.ingestion.importers.recipe_importer import RecipeImporter
from app.ingestion.loaders.csv_loader import CsvLoader
from app.ingestion.parsers.indian_food_parser import IndianFoodParser
from app.ingestion.normalizers.ingredient_normalizer import IngredientNormalizer

DATASET_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "dataset",
    "Cleaned_Indian_Food_Dataset.csv"
)

REQUIRED_COLUMNS = ["TranslatedRecipeName", "TranslatedInstructions", "Cleaned-Ingredients"]

async def check_idempotency(db_session) -> int:
    """Returns the current count of recipes in the database."""
    result = await db_session.execute(select(Recipe.id))
    rows = result.scalars().all()
    return len(rows)

async def clear_database(db_session):
    """Truncates recipe-related tables for a forced re-import."""
    print("Clearing existing recipes and ingredients due to --force flag...")
    # CASCADE will clear recipe_ingredients, nutrition_data, user_feedback, etc.
    await db_session.execute(text("TRUNCATE TABLE recipes CASCADE;"))
    await db_session.execute(text("TRUNCATE TABLE ingredients CASCADE;"))
    await db_session.commit()
    print("Database cleared.")

def validate_csv(path: str):
    """Verifies CSV existence and required headers."""
    if not os.path.exists(path):
        print(f"ERROR: Dataset not found at {path}")
        sys.exit(1)

    try:
        with open(path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            missing = [col for col in REQUIRED_COLUMNS if col not in header]
            if missing:
                print(f"ERROR: Dataset is missing required columns: {missing}")
                print(f"Found headers: {header}")
                sys.exit(1)
    except Exception as e:
        print(f"ERROR: Failed to validate CSV file: {e}")
        sys.exit(1)

class ProgressReportingCsvLoader(CsvLoader):
    """Wraps CsvLoader to report progress every 500 rows."""
    def load(self, source_path: str):
        count = 0
        for row in super().load(source_path):
            count += 1
            if count % 500 == 0:
                print(f"  ... processed {count} records ...")
            yield row
        print(f"Finished loading {count} total records.")

async def main():
    parser = argparse.ArgumentParser(description="Seed the production database with Indian Food Dataset.")
    parser.add_argument("--force", action="store_true", help="Clear existing recipes and ingredients before seeding.")
    args = parser.parse_args()

    print("=========================================")
    print(" Database Seeding: Indian Food Dataset")
    print("=========================================")

    validate_csv(DATASET_PATH)
    print("[OK] CSV Validation passed.")

    start_time = time.time()

    async with AsyncSessionLocal() as db_session:
        recipe_count = await check_idempotency(db_session)

        if recipe_count > 0:
            if not args.force:
                print(f"\n[IDEMPOTENT] Database already contains {recipe_count} recipes.")
                print("Seeding skipped. Use --force to clear and re-import.")
                sys.exit(0)
            else:
                await clear_database(db_session)

        print("\nStarting Import Pipeline...")
        normalizer = IngredientNormalizer(db_session)
        loader = ProgressReportingCsvLoader()
        recipe_parser = IndianFoodParser(normalizer=normalizer)
        importer = RecipeImporter(db_session=db_session, normalizer=normalizer, batch_size=500)

        try:
            stats = await importer.import_dataset(
                loader=loader,
                parser=recipe_parser,
                source_path=DATASET_PATH
            )

            # Commit any remaining changes in the session
            await db_session.commit()

        except Exception as e:
            await db_session.rollback()
            print(f"\nCRITICAL ERROR during import: {e}")
            sys.exit(1)

    duration = time.time() - start_time

    # Save Report
    os.makedirs(os.path.join(os.path.dirname(__file__), "..", "reports"), exist_ok=True)
    report_path = os.path.join(os.path.dirname(__file__), "..", "reports", "import_summary.json")

    report = {
        "recipes_imported": stats.successful_recipes,
        "ingredients_created": len(importer.normalizer.cache), # Estimate from cache
        "recipe_ingredients_created": -1, # Will be verified by verify_database.py
        "nutrition_rows_created": stats.successful_recipes, # Handled by importer logic
        "duplicates_skipped": stats.skipped_duplicates,
        "failed_rows": stats.skipped_malformed + stats.failed_batches * importer.batch_size,
        "import_duration_seconds": round(duration, 2),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    with open(report_path, "w") as f:
        json.dump(report, f, indent=4)

    print("\n=========================================")
    print(" Import Summary")
    print("=========================================")
    print(f"Total Processed:    {stats.total_processed}")
    print(f"Inserted:           {stats.successful_recipes}")
    print(f"Skipped Duplicates: {stats.skipped_duplicates}")
    print(f"Skipped Malformed:  {stats.skipped_malformed}")
    print(f"Failed Batches:     {stats.failed_batches}")
    print(f"Duration:           {round(duration, 2)} seconds")
    print(f"Report saved to:    reports/import_summary.json")
    print("=========================================\n")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
