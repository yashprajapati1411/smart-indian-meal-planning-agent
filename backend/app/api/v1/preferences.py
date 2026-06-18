from fastapi import APIRouter, Depends, HTTPException
from uuid import UUID
from app.api.deps import get_preference_repository
from app.repositories.preference import PreferenceRepository
from app.schemas.common import SuccessResponse
from app.schemas.preference import PreferenceUpdate, PreferenceResponse

router = APIRouter(prefix="/preferences", tags=["Preferences"])

@router.get("/{user_id}", response_model=SuccessResponse[PreferenceResponse])
async def get_preferences(
    user_id: UUID,
    repo: PreferenceRepository = Depends(get_preference_repository)
):
    pref = await repo.get_user_preferences(user_id)
    if not pref:
        # Auto-create default preferences if they don't exist
        pref = await repo.update_preferences(user_id, {})
        await repo.db.commit()
    return SuccessResponse(data=PreferenceResponse.model_validate(pref))

@router.put("/{user_id}", response_model=SuccessResponse[PreferenceResponse])
async def update_preferences(
    user_id: UUID,
    pref_in: PreferenceUpdate,
    repo: PreferenceRepository = Depends(get_preference_repository)
):
    pref_data = pref_in.model_dump(exclude_unset=True)
    pref = await repo.update_preferences(user_id, pref_data)
    await repo.db.commit()
    
    if not pref:
        raise HTTPException(status_code=404, detail="Preferences not found")
    return SuccessResponse(data=PreferenceResponse.model_validate(pref))
