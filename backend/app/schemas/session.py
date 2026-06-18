from pydantic import BaseModel
from uuid import UUID

class AnonymousSessionCreate(BaseModel):
    pass

class AnonymousSessionResponse(BaseModel):
    session_token: UUID

    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "session_token": "123e4567-e89b-12d3-a456-426614174000"
            }
        }
