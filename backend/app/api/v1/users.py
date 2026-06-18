from fastapi import APIRouter, Depends, HTTPException
from uuid import UUID
from app.api.deps import get_user_repository
from app.repositories.user import UserRepository
from app.schemas.common import SuccessResponse
from app.schemas.user import UserCreate, AnonymousUserCreate, UserResponse

router = APIRouter(prefix="/users", tags=["Users"])

@router.post("/anonymous", response_model=SuccessResponse[UserResponse])
async def create_anonymous_user(
    repo: UserRepository = Depends(get_user_repository)
):
    user = await repo.create_anonymous_user()
    await repo.db.commit()
    return SuccessResponse(data=UserResponse.model_validate(user))

@router.post("", response_model=SuccessResponse[UserResponse])
async def create_user(
    user_in: UserCreate,
    repo: UserRepository = Depends(get_user_repository)
):
    # This is a thin controller - in a real world with a UserService, 
    # password hashing would happen there. For phase 1, repository handles basic insert.
    user_data = {
        "display_name": user_in.display_name,
        "email": user_in.email,
        "password_hash": "dummy_hash_phase1", # DO NOT store plaintext password
        "is_anonymous": False,
        "is_active": True
    }
    user = await repo.create_user(user_data)
    await repo.db.commit()
    return SuccessResponse(data=UserResponse.model_validate(user))

@router.get("/{user_id}", response_model=SuccessResponse[UserResponse])
async def get_user(
    user_id: UUID,
    repo: UserRepository = Depends(get_user_repository)
):
    user = await repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return SuccessResponse(data=UserResponse.model_validate(user))
