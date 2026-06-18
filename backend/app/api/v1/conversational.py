from fastapi import APIRouter, Depends
from app.api.deps import get_conversational_service
from app.services.conversational import ConversationalService
from app.schemas.common import SuccessResponse
from app.schemas.conversation import ChatRequest, ChatResponse

router = APIRouter(prefix="/chat", tags=["Conversational"])

@router.post("", response_model=SuccessResponse[ChatResponse])
async def chat(
    req: ChatRequest,
    conversational_service: ConversationalService = Depends(get_conversational_service)
):
    """
    Unified entry point for conversational interactions.
    Handles natural language queries to generate recommendations or meal plans.
    """
    response = await conversational_service.process_message(req)
    return SuccessResponse(data=response)
