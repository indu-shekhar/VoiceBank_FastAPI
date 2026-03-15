"""
Face Authentication Service — FastAPI application entry-point.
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
    logger.info(f"{settings.SERVICE_NAME} ready on :{settings.SERVICE_PORT}")
    yield
    logger.info(f"{settings.SERVICE_NAME} shutting down")


app = FastAPI(
    title="Face Authentication Service",
    description=(
        "Microservice for face-encoding extraction and verification "
        "using dlib ResNet (128-dim encodings)."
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
