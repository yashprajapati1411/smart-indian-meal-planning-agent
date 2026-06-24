import time
import logging
from typing import List, Dict, Tuple, Optional
from app.core.config import settings

logger = logging.getLogger(__name__)

class EmbeddingService:
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        cache_ttl_seconds: int = 60
    ):
        self.provider = settings.EMBEDDING_PROVIDER.lower()
        self.model_name = model or settings.EMBEDDING_MODEL
        self.cache_ttl = cache_ttl_seconds
        self._query_cache: Dict[str, Tuple[List[float], float]] = {}

        logger.info(f"Initializing EmbeddingService with provider='{self.provider}', model='{self.model_name}'")

        if self.provider == "local":
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError:
                raise ImportError("Please install sentence-transformers to use the local embedding provider.")

            logger.info("Loading local SentenceTransformer model...")
            self.model = SentenceTransformer(self.model_name)
            self.expected_dimension = self.model.get_sentence_embedding_dimension()
            logger.info(f"Local model loaded. Dimension: {self.expected_dimension}")

            # One-time model warm-up
            logger.info("Performing one-time model warm-up...")
            self.model.encode(["warmup"])
            logger.info("Model warm-up complete.")

        elif self.provider == "gemini":
            from langchain_google_genai import GoogleGenerativeAIEmbeddings
            key = api_key or settings.GOOGLE_API_KEY or settings.GEMINI_API_KEY or "dummy_key"
            self.embeddings = GoogleGenerativeAIEmbeddings(
                model=self.model_name,
                google_api_key=key
            )
            # Default dimension for gemini-embedding-001
            self.expected_dimension = 3072
            logger.info(f"Gemini embeddings configured. Expected dimension: {self.expected_dimension}")
        else:
            raise ValueError(f"Unsupported EMBEDDING_PROVIDER: {self.provider}")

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

        if self.provider == "local":
            vectors = self.model.encode(texts).tolist()
        else:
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

        if self.provider == "local":
            vector = self.model.encode([text])[0].tolist()
        else:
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
