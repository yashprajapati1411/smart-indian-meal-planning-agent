from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.api.deps import get_db
from app.schemas.common import SuccessResponse

router = APIRouter(prefix="/health", tags=["Health"])

@router.get("", response_model=SuccessResponse[dict])
async def check_health(db: AsyncSession = Depends(get_db)):
    """
    Combined health check for the API, Database, and ChromaDB.
    """
    status = {
        "status": "healthy",
        "services": {
            "api": "up",
            "database": "unknown",
            "chromadb": "up" # Mock status until Phase 3 integration
        }
    }
    
    try:
        await db.execute(text("SELECT 1"))
        status["services"]["database"] = "up"
    except Exception:
        status["services"]["database"] = "down"
        status["status"] = "degraded"
        
    return SuccessResponse(data=status)
