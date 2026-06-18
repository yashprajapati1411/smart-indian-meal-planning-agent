from fastapi import APIRouter, Depends
from app.api.deps import get_meal_planner_service
from app.services.meal_planner import MealPlannerService
from app.schemas.common import SuccessResponse
from app.schemas.meal_plan import MealPlanRequest, MealPlanResponse

router = APIRouter(prefix="/meal-plans", tags=["Meal Planning"])

@router.post("/generate", response_model=SuccessResponse[MealPlanResponse])
async def generate_meal_plan(
    req: MealPlanRequest,
    meal_planner_service: MealPlannerService = Depends(get_meal_planner_service)
):
    """
    Generates a personalized meal plan and shopping list based on user preferences,
    available ingredients, and requested days/slots.
    """
    meal_plan = await meal_planner_service.generate_meal_plan(
        user_id=req.user_id,
        days=req.days,
        slots=req.slots,
        available_ingredients=req.available_ingredients
    )
    return SuccessResponse(data=meal_plan)
