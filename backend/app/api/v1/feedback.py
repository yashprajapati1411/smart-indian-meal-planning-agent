from fastapi import APIRouter, Depends, HTTPException
from uuid import UUID
from app.api.deps import get_feedback_repository
from app.repositories.feedback import FeedbackRepository
from app.schemas.common import SuccessResponse
from app.schemas.feedback import FeedbackCreate, FeedbackResponse

router = APIRouter(prefix="/feedback", tags=["Feedback"])

@router.post("/{user_id}", response_model=SuccessResponse[FeedbackResponse])
async def create_feedback(
    user_id: UUID,
    feedback_in: FeedbackCreate,
    repo: FeedbackRepository = Depends(get_feedback_repository)
):
    feedback = await repo.create_feedback({
        "user_id": user_id,
        "recipe_id": feedback_in.recipe_id,
        "feedback_type": feedback_in.feedback_type,
        "rating": feedback_in.rating,
        "notes": feedback_in.notes
    })
    await repo.db.commit()
    return SuccessResponse(data=FeedbackResponse.model_validate(feedback))

@router.get("/{user_id}", response_model=SuccessResponse[list[FeedbackResponse]])
async def get_user_feedback(
    user_id: UUID,
    repo: FeedbackRepository = Depends(get_feedback_repository)
):
    feedbacks = await repo.get_user_feedback(user_id=user_id)
    return SuccessResponse(data=[FeedbackResponse.model_validate(f) for f in feedbacks])
