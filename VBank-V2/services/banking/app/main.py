"""
Banking Service — FastAPI application entry-point.
"""
from contextlib import asynccontextmanager

import asyncio

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import get_settings
from app.db.mongodb import connect_to_mongodb, close_mongodb_connection, get_database
from app.db.redis_client import connect_to_redis, close_redis_connection, get_redis
from app.core.biometric_client import start_http_client, stop_http_client
from app.core.intent import train_model
from app.core.indic_pipeline import warm_up_pipeline
from app.api.routes.auth import router as auth_router
from app.api.routes.banking import router as banking_router
from app.api.schemas import HealthResponse

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.SERVICE_NAME} …")

    if (not settings.DEBUG) and (
        settings.JWT_SECRET_KEY == "CHANGE_ME_WITH_ENV_SECRET" or len(settings.JWT_SECRET_KEY) < 32
    ):
        raise RuntimeError("Unsafe JWT_SECRET_KEY. Set a strong secret via environment variables.")

    await connect_to_mongodb()
    await connect_to_redis()
    await start_http_client()
    train_model()

    # Pre-load faster-whisper + IndicTrans2 so the first voice command has no cold-start delay.
    # warm_up_pipeline() is sync and CPU-heavy; run in thread pool to avoid blocking the loop.
    await asyncio.get_running_loop().run_in_executor(None, warm_up_pipeline)

    logger.info(f"{settings.SERVICE_NAME} ready on :{settings.SERVICE_PORT}")
    yield

    logger.info(f"Shutting down {settings.SERVICE_NAME} …")
    await stop_http_client()
    await close_redis_connection()
    await close_mongodb_connection()
    logger.info(f"{settings.SERVICE_NAME} stopped")


app = FastAPI(
    title="VoiceBank Banking Service",
    description="""
Main banking gateway with biometric authentication.

## Features
- Register / login with voice + face biometrics
- OTP generation & verification (voice liveness)
- Voice command processing (intent classification)
- Balance inquiry, secure transfers, transaction history

## Architecture (VBank-V2)
- Voice Auth & Face Auth services via HTTP (Docker networking)
- MongoDB for persistent data
- Redis for sessions, OTP, and caching
- No RabbitMQ — simpler operational footprint
""",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_allow_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(banking_router)


@app.get("/")
async def root():
    return {"service": settings.SERVICE_NAME, "version": "2.0.0", "docs": "/docs", "health": "/health"}


@app.get("/health", response_model=HealthResponse)
async def health_check():
    mongo_status = redis_status = voice_status = face_status = "unknown"

    try:
        await get_database().command("ping")
        mongo_status = "healthy"
    except Exception as e:
        mongo_status = f"unhealthy: {e}"

    try:
        await get_redis().ping()
        redis_status = "healthy"
    except Exception as e:
        redis_status = f"unhealthy: {e}"

    async with httpx.AsyncClient(timeout=5.0) as c:
        try:
            r = await c.get(f"{settings.VOICE_AUTH_SERVICE_URL}/api/v1/health")
            voice_status = "healthy" if r.status_code == 200 else f"unhealthy: {r.status_code}"
        except Exception as e:
            voice_status = f"unreachable: {e}"

        try:
            r = await c.get(f"{settings.FACE_AUTH_SERVICE_URL}/api/v1/health")
            face_status = "healthy" if r.status_code == 200 else f"unhealthy: {r.status_code}"
        except Exception as e:
            face_status = f"unreachable: {e}"

    overall = "healthy" if all(s == "healthy" for s in [mongo_status, redis_status]) else "degraded"

    return HealthResponse(
        status=overall,
        service=settings.SERVICE_NAME,
        version="2.0.0",
        mongodb=mongo_status,
        redis=redis_status,
        voice_auth=voice_status,
        face_auth=face_status,
    )
