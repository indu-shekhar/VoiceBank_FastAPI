"""
Face Auth API — Pydantic schemas.
"""
from typing import Optional, List
from pydantic import BaseModel

from app.config import get_settings

settings = get_settings()


class EmbeddingResponse(BaseModel):
    success: bool
    embedding: Optional[str] = None
    embedding_shape: Optional[List[int]] = None
    embedding_version: str = settings.EMBEDDING_VERSION
    error: Optional[str] = None


class VerifyRequest(BaseModel):
    embedding1: str
    embedding1_shape: List[int] = [128]
    embedding2: str
    embedding2_shape: List[int] = [128]
    tolerance: float = 0.6


class VerifyResponse(BaseModel):
    success: bool
    is_match: Optional[bool] = None
    distance: Optional[float] = None
    tolerance: float
    error: Optional[str] = None


class FaceLocation(BaseModel):
    top: int
    right: int
    bottom: int
    left: int


class DetectResponse(BaseModel):
    success: bool
    faces: List[FaceLocation] = []
    count: int = 0
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
