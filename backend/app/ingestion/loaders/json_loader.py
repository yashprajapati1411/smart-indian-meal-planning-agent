from __future__ import annotations
import json
from typing import Generator
from app.ingestion.loaders.base import BaseLoader

class JsonLoader(BaseLoader):
    """
    Loader for streaming JSON records. Supports both standard JSON arrays
    and JSON Lines (one JSON object per line) formats.
    """
    def load(self, source_path: str) -> Generator[dict, None, None]:
        with open(source_path, mode="r", encoding="utf-8") as f:
            # Inspect first non-whitespace character to guess the structure
            first_char = ""
            for line in f:
                stripped = line.strip()
                if stripped:
                    first_char = stripped[0]
                    break

            f.seek(0)

            if first_char == "[":
                # Read as JSON array
                data = json.load(f)
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict):
                            yield item
                elif isinstance(data, dict):
                    yield data
            else:
                # Read as JSON Lines
                for line in f:
                    stripped = line.strip()
                    if stripped:
                        try:
                            yield json.loads(stripped)
                        except json.JSONDecodeError:
                            continue
