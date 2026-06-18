from pydantic import BaseModel
from typing import Dict, Any
from app.models.database import Recipe

class VectorResult(BaseModel):
    """
    Lightweight candidate representing a recipe from VectorSearchService.
    Does NOT contain the full Recipe DB entity.
    """
    recipe_id: str
    similarity_score: float
    retrieval_source: str = "vector"
    metadata: Dict[str, Any]


class RetrievedRecipe:
    """
    Lightweight wrapper combining a Recipe model with retrieval metadata.
    Avoids mutating ORM entities directly.
    """
    def __init__(self, recipe: Recipe, retrieval_source: str, similarity_score: float):
        self.recipe = recipe
        self.retrieval_source = retrieval_source
        self.similarity_score = similarity_score

    def __getattr__(self, name: str) -> Any:
        return getattr(self.recipe, name)

    def __repr__(self) -> str:
        return f"<RetrievedRecipe id={self.recipe.id} name={self.recipe.name} source={self.retrieval_source}>"

