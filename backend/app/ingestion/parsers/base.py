from __future__ import annotations
from app.ingestion.types import ParsedRecipe

class BaseParser:
    """
    Abstract base class for dataset parsers.
    """
    def parse(self, raw_record: dict) -> ParsedRecipe | None:
        """
        Parses a raw record dictionary into a ParsedRecipe object.
        Returns None if the record is malformed or invalid.
        """
        raise NotImplementedError
