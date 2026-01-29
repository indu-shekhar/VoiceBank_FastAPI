"""
Face Authentication Service - FastAPI Application Entry Point
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import get_settings
from app.routes import router
from app.message_queue import start_consumer, stop_consumer

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    logger.info(f"Starting {settings.SERVICE_NAME}...")
    
    # Start RabbitMQ consumer
    try:
        await start_consumer()
    except Exception as e:
        logger.warning(f"RabbitMQ connection failed (HTTP endpoints still available): {e}")
    
    logger.info(f"{settings.SERVICE_NAME} started on port {settings.SERVICE_PORT}")
    
    yield
    
    # Shutdown
    logger.info(f"Shutting down {settings.SERVICE_NAME}...")
    await stop_consumer()
    logger.info(f"{settings.SERVICE_NAME} stopped")


# Create FastAPI app
app = FastAPI(
    title="Face Authentication Service",
    description="""
    Microservice for face embedding extraction and verification.
    
    ## Features
    - Extract 128-dimensional face encodings using dlib ResNet
    - Verify face identity using Euclidean distance
    - Detect faces in images
    - RabbitMQ integration for async processing
    
    ## Embedding Version
    Current embedding model version: `{}`
    """.format(settings.EMBEDDING_VERSION),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router)


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": settings.SERVICE_NAME,
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/v1/health"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.SERVICE_HOST,
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG
    )
