from __future__ import annotations
import csv
from typing import Generator
from app.ingestion.loaders.base import BaseLoader

class CsvLoader(BaseLoader):
    """
    Loader for streaming CSV records one by one using csv.DictReader.
    """
    def load(self, source_path: str) -> Generator[dict, None, None]:
        with open(source_path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                yield row
