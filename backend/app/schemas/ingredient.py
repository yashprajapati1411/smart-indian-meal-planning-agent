from pydantic import BaseModel
from typing import list, Optional
from uuid import UUID

class IngredientSchema(BaseModel):
    id: UUID
    name: str
    slug: str
    category: str
    aliases: list[str] = []
    is_common: bool

    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "name": "Potato",
                "slug": "potato",
                "category": "vegetables",
                "aliases": ["aloo", "batata"],
                "is_common": True
            }
        }
