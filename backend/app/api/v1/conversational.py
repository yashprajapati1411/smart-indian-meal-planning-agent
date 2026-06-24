import logging
from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import get_conversational_service
from app.services.conversational import ConversationalService
from app.schemas.common import SuccessResponse
from app.schemas.conversation import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)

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
    try:
        response = await conversational_service.process_message(req)
        return SuccessResponse(data=response)
    except Exception as e:
        error_str = str(e)
        error_type = type(e).__name__
        error_module = type(e).__module__
        
        # Check if it's an external Gemini API error (e.g. 503 UNAVAILABLE)
        is_gemini_error = False
        if "google" in error_module.lower() or "genai" in error_module.lower():
            is_gemini_error = True
        elif "503" in error_str and "UNAVAILABLE" in error_str:
            is_gemini_error = True
            
        if is_gemini_error:
            logger.error(f"Gemini API Error: {error_type} - {error_str}", exc_info=True)
            raise HTTPException(
                status_code=503,
                detail="Gemini is temporarily unavailable. Please try again in a few moments."
            )
            
        # Re-raise any other internal server errors
        raise
