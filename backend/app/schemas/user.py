from pydantic import BaseModel, EmailStr, ConfigDict
from uuid import UUID
from datetime import datetime

class UserCreate(BaseModel):
    display_name: str
    email: EmailStr
    password: str

class AnonymousUserCreate(BaseModel):
    pass

class UserResponse(BaseModel):
    id: UUID
    display_name: str | None = None
    email: EmailStr | None = None
    is_anonymous: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
