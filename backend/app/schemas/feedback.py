from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import datetime

class FeedbackCreate(BaseModel):
    recipe_id: UUID
    feedback_type: str
    rating: int | None = None
    notes: str | None = None

class FeedbackResponse(BaseModel):
    id: UUID
    user_id: UUID
    recipe_id: UUID
    feedback_type: str
    rating: int | None = None
    notes: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
