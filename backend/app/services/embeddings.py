import time
from typing import List, Dict, Tuple, Optional
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from app.core.config import settings

class EmbeddingService:
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "models/text-embedding-004",
        cache_ttl_seconds: int = 60
    ):
        key = api_key or settings.GOOGLE_API_KEY or settings.GEMINI_API_KEY or "dummy_key"
        self.embeddings = GoogleGenerativeAIEmbeddings(
            model=model,
            google_api_key=key
        )
        self.expected_dimension = 768
        self.cache_ttl = cache_ttl_seconds
        # In-memory query cache: {text: (embedding, expiry_timestamp)}
        self._query_cache: Dict[str, Tuple[List[float], float]] = {}

    def _validate_dimensions(self, vectors: List[List[float]]) -> None:
        """Validates that all generated embeddings match the expected dimension."""
        for vec in vectors:
            if len(vec) != self.expected_dimension:
                raise ValueError(
                    f"Embedding dimension mismatch: expected {self.expected_dimension}, got {len(vec)}"
                )

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Generates embeddings for a list of texts.
        Used for indexing documents in batches.
        """
        if not texts:
            return []
        
        vectors = self.embeddings.embed_documents(texts)
        self._validate_dimensions(vectors)
        return vectors

    def embed_query(self, text: str) -> List[float]:
        """
        Generates embedding for a single query text.
        Implements short TTL caching.
        """
        now = time.time()
        self._cleanup_cache(now)

        if text in self._query_cache:
            vector, expiry = self._query_cache[text]
            if now < expiry:
                return vector

        vector = self.embeddings.embed_query(text)
        self._validate_dimensions([vector])

        # Cache result
        self._query_cache[text] = (vector, now + self.cache_ttl)
        return vector

    def _cleanup_cache(self, now: float) -> None:
        """Removes expired entries from the query cache."""
        expired = [text for text, (_, expiry) in self._query_cache.items() if now >= expiry]
        for text in expired:
            self._query_cache.pop(text, None)
