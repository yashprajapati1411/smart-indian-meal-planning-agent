from __future__ import annotations
from typing import Generator

class BaseLoader:
    """
    Abstract base class for streaming dataset loaders.
    """
    def load(self, source_path: str) -> Generator[dict, None, None]:
        """
        Lazily reads the data source and yields records as dictionaries.
        """
        raise NotImplementedError
