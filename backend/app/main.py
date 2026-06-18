import time
import uuid
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.session import engine
from app.db.chroma import get_chroma_client
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from app.schemas.common import ErrorResponse, ErrorDetails

from app.api.v1 import health
from app.api.v1 import users
from app.api.v1 import preferences
from app.api.v1 import recipes
from app.api.v1 import feedback
from app.api.v1 import recommendations
from app.api.v1 import meal_plans
from app.api.v1 import conversational
from app.api.v1 import sessions


# Setup logging
setup_logging()
logger = logging.getLogger("app.main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup Events
    logger.info("Starting up Smart Indian Meal Planning Agent Backend...")
    
    # Validate PostgreSQL connection
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("PostgreSQL Connected")
    except Exception as e:
        logger.error(f"PostgreSQL connection failed on startup: {str(e)}")

    # Validate ChromaDB connection
    try:
        chroma = get_chroma_client()
        collection = chroma.get_collection()
        logger.info("ChromaDB Connected")
    except Exception as e:
        logger.error(f"Failed to initialize ChromaDB connection on startup: {str(e)}")
        
    yield
    
    # Shutdown Events
    logger.info("Shutting down Smart Indian Meal Planning Agent Backend...")

# Custom Request Logging Middleware
class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_header = settings.REQUEST_ID_HEADER
        request_id = request.headers.get(req_header, str(uuid.uuid4()))
        # Make request_id accessible in request state
        request.state.request_id = request_id
        
        start_time = time.time()
        logger.info(f"[{request_id}] Entry - Method: {request.method} Path: {request.url.path} Client: {request.client.host if request.client else 'Unknown'}")
        
        try:
            response = await call_next(request)
            process_time = (time.time() - start_time) * 1000
            response.headers[req_header] = request_id
            logger.info(f"[{request_id}] Exit - Status: {response.status_code} Duration: {process_time:.2f}ms")
            return response
        except Exception as e:
            process_time = (time.time() - start_time) * 1000
            logger.error(f"[{request_id}] Failed - Error: {str(e)} Duration: {process_time:.2f}ms", exc_info=True)
            # Do not return JSONResponse directly here, let exception handlers catch it unless it's catastrophic.
            raise e

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan
)

# Set CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Set Logging middleware
app.add_middleware(LoggingMiddleware)

# Global Exception Handlers
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    error_response = ErrorResponse(
        error=ErrorDetails(
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details={"errors": exc.errors()}
        )
    )
    return JSONResponse(status_code=422, content=error_response.model_dump())

@app.exception_handler(IntegrityError)
async def integrity_exception_handler(request: Request, exc: IntegrityError):
    error_response = ErrorResponse(
        error=ErrorDetails(
            code="CONFLICT",
            message="Database integrity error (e.g., duplicate record)",
            details={"details": str(exc.orig) if hasattr(exc, "orig") else str(exc)}
        )
    )
    return JSONResponse(status_code=409, content=error_response.model_dump())

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    error_response = ErrorResponse(
        error=ErrorDetails(
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected error occurred."
        )
    )
    return JSONResponse(status_code=500, content=error_response.model_dump())

# Register API Routers
from fastapi import APIRouter
api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(users.router)
api_router.include_router(preferences.router)
api_router.include_router(recipes.router)
api_router.include_router(feedback.router)
api_router.include_router(recommendations.router)
api_router.include_router(meal_plans.router)
api_router.include_router(conversational.router)
api_router.include_router(sessions.router)

app.include_router(api_router)
