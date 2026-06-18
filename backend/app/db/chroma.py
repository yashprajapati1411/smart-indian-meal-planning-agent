import chromadb
from app.core.config import settings

class ChromaDBClient:
    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = chromadb.HttpClient(
                host=settings.CHROMADB_HOST,
                port=settings.CHROMADB_PORT
            )
        return self._client

    def get_collection(self, collection_name: str | None = None, version: str | None = None):
        """
        Retrieves or creates a versioned collection with Cosine similarity.
        """
        if not collection_name:
            v = version or settings.CHROMADB_ACTIVE_COLLECTION_VERSION
            collection_name = f"{settings.CHROMADB_COLLECTION_NAME}_{v}" if v else settings.CHROMADB_COLLECTION_NAME

        return self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )

# Singleton client instance
chroma_client_instance = None

def get_chroma_client() -> ChromaDBClient:
    global chroma_client_instance
    if chroma_client_instance is None:
        chroma_client_instance = ChromaDBClient()
    return chroma_client_instance
