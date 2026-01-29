"""
Banking Service - FastAPI Application Entry Point
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import get_settings
from app.database import connect_to_mongodb, close_mongodb_connection
from app.redis_client import connect_to_redis, close_redis_connection
from app.message_queue import mq_client
from app.routes import auth_router, banking_router
from app.models import HealthResponse

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    logger.info(f"Starting {settings.SERVICE_NAME}...")
    
    # Connect to MongoDB
    try:
        await connect_to_mongodb()
    except Exception as e:
        logger.error(f"MongoDB connection failed: {e}")
        raise
    
    # Connect to Redis
    try:
        await connect_to_redis()
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        raise
    
    # Connect to RabbitMQ
    try:
        await mq_client.connect()
    except Exception as e:
        logger.warning(f"RabbitMQ connection failed (HTTP fallback available): {e}")
    
    # Train intent model
    from app.intent import _train_model
    _train_model()
    
    logger.info(f"{settings.SERVICE_NAME} started on port {settings.SERVICE_PORT}")
    
    yield
    
    # Shutdown
    logger.info(f"Shutting down {settings.SERVICE_NAME}...")
    
    await mq_client.close()
    await close_redis_connection()
    await close_mongodb_connection()
    
    logger.info(f"{settings.SERVICE_NAME} stopped")


# Create FastAPI app
app = FastAPI(
    title="VoiceBank Banking Service",
    description="""
    Main banking service with biometric authentication integration.
    
    ## Features
    - User registration with voice + face biometrics
    - Biometric login (voice + face verification)
    - OTP generation and verification for liveness
    - Voice command processing
    - Balance inquiry, transfers, transaction history
    
    ## Architecture
    - Communicates with Voice Auth Service and Face Auth Service via RabbitMQ
    - Uses MongoDB for user/transaction storage
    - Uses Redis for sessions, OTP, and caching
    """,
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
app.include_router(auth_router)
app.include_router(banking_router)


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": settings.SERVICE_NAME,
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    mongodb_status = "unknown"
    redis_status = "unknown"
    rabbitmq_status = "unknown"
    
    # Check MongoDB
    try:
        from app.database import get_database
        db = get_database()
        await db.command("ping")
        mongodb_status = "healthy"
    except Exception as e:
        mongodb_status = f"unhealthy: {e}"
    
    # Check Redis
    try:
        from app.redis_client import get_redis
        redis = get_redis()
        await redis.ping()
        redis_status = "healthy"
    except Exception as e:
        redis_status = f"unhealthy: {e}"
    
    # Check RabbitMQ
    try:
        if mq_client.connection and not mq_client.connection.is_closed:
            rabbitmq_status = "healthy"
        else:
            rabbitmq_status = "disconnected"
    except Exception as e:
        rabbitmq_status = f"unhealthy: {e}"
    
    overall_status = "healthy" if all(
        s == "healthy" for s in [mongodb_status, redis_status]
    ) else "degraded"
    
    return HealthResponse(
        status=overall_status,
        service=settings.SERVICE_NAME,
        version="1.0.0",
        mongodb=mongodb_status,
        redis=redis_status,
        rabbitmq=rabbitmq_status
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.SERVICE_HOST,
        port=settings.SERVICE_PORT,
        reload=settings.DEBUG
    )
