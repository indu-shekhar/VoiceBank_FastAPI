"""
Voice Authentication Service — FastAPI application entry-point.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import get_settings
from app.api.routes import router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.SERVICE_NAME} …")
    # Pre-load the ECAPA-TDNN model so the first request is fast
    try:
        from app.core.voice_processor import get_embedding_model
        get_embedding_model()
    except Exception as e:
        logger.warning(f"Model pre-load failed (will retry on first request): {e}")
    logger.info(f"{settings.SERVICE_NAME} ready on :{settings.SERVICE_PORT}")
    yield
    logger.info(f"{settings.SERVICE_NAME} shutting down")


app = FastAPI(
    title="Voice Authentication Service",
    description=(
        "Microservice for speaker-embedding extraction and verification "
        "using SpeechBrain ECAPA-TDNN (192-dim embeddings)."
    ),
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
async def root():
    return {"service": settings.SERVICE_NAME, "version": "2.0.0", "docs": "/docs"}
