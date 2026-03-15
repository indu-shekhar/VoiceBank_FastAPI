"""
Voice Auth API — Pydantic schemas (request / response models).
"""
from typing import Optional, List
from pydantic import BaseModel

from app.config import get_settings

settings = get_settings()


class EmbeddingResponse(BaseModel):
    success: bool
    embedding: Optional[str] = None          # base64
    embedding_shape: Optional[List[int]] = None
    embedding_version: str = settings.EMBEDDING_VERSION
    error: Optional[str] = None


class VerifyRequest(BaseModel):
    embedding1: str                           # base64
    embedding1_shape: List[int] = [1, 192]
    embedding2: Optional[str] = None          # base64
    embedding2_shape: List[int] = [1, 192]
    threshold: float = 0.75


class VerifyResponse(BaseModel):
    success: bool
    is_match: Optional[bool] = None
    distance: Optional[float] = None
    threshold: float
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    embedding_model: str
