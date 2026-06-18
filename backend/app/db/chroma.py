import chromadb
from app.core.config import settings

class ChromaDBClient:
    def __init__(self):
        self.client = chromadb.HttpClient(
            host=settings.CHROMADB_HOST,
            port=settings.CHROMADB_PORT
        )

    def get_collection(self):
        """
        Retrieves or creates the recipes collection with Cosine similarity.
        """
        return self.client.get_or_create_collection(
            name=settings.CHROMADB_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )

# Singleton client instance
chroma_client_instance = None

def get_chroma_client() -> ChromaDBClient:
    global chroma_client_instance
    if chroma_client_instance is None:
        chroma_client_instance = ChromaDBClient()
    return chroma_client_instance
