"""
Voice Authentication Service - FastAPI Routes
"""
import base64
from typing import Optional, List
import numpy as np

from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from pydantic import BaseModel
from loguru import logger

from app.config import get_settings
from app.voice_processor import (
    extract_embedding_from_bytes,
    verify_voice,
    cleanup_temp_file
)

settings = get_settings()
router = APIRouter(prefix="/api/v1", tags=["Voice Authentication"])


# Request/Response Models
class EmbeddingResponse(BaseModel):
    success: bool
    embedding: Optional[str] = None  # Base64 encoded
    embedding_shape: Optional[List[int]] = None
    embedding_version: str = settings.EMBEDDING_VERSION
    error: Optional[str] = None


class VerifyRequest(BaseModel):
    embedding1: str  # Base64 encoded stored embedding
    embedding1_shape: List[int] = [1, 192]
    embedding2: Optional[str] = None  # Base64 encoded test embedding
    embedding2_shape: List[int] = [1, 192]
    threshold: float = 0.8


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


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    return HealthResponse(
        status="healthy",
        service=settings.SERVICE_NAME,
        version="1.0.0",
        embedding_model=settings.EMBEDDING_MODEL
    )


@router.post("/extract-embedding", response_model=EmbeddingResponse)
async def extract_embedding_endpoint(
    audio: UploadFile = File(..., description="Audio file to extract embedding from")
):
    """
    Extract speaker embedding from audio file.
    
    Returns 192-dimensional ECAPA-TDNN embedding.
    """
    temp_path = None
    try:
        # Read audio bytes
        audio_bytes = await audio.read()
        
        if len(audio_bytes) == 0:
            raise HTTPException(status_code=400, detail="Empty audio file")
        
        logger.info(f"Extracting embedding from {audio.filename}, size: {len(audio_bytes)} bytes")
        
        # Extract embedding
        embedding, temp_path = extract_embedding_from_bytes(audio_bytes, audio.filename)
        
        # Encode to base64 for transport
        embedding_b64 = base64.b64encode(embedding.astype(np.float32).tobytes()).decode()
        
        return EmbeddingResponse(
            success=True,
            embedding=embedding_b64,
            embedding_shape=list(embedding.shape),
            embedding_version=settings.EMBEDDING_VERSION
        )
        
    except Exception as e:
        logger.error(f"Embedding extraction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        if temp_path:
            cleanup_temp_file(temp_path)


@router.post("/verify", response_model=VerifyResponse)
async def verify_embeddings(request: VerifyRequest):
    """
    Verify if two embeddings belong to the same speaker.
    
    Uses cosine distance with configurable threshold.
    """
    try:
        # Decode embeddings
        emb1_bytes = base64.b64decode(request.embedding1)
        embedding1 = np.frombuffer(emb1_bytes, dtype=np.float32).reshape(request.embedding1_shape)
        
        emb2_bytes = base64.b64decode(request.embedding2)
        embedding2 = np.frombuffer(emb2_bytes, dtype=np.float32).reshape(request.embedding2_shape)
        
        # Verify
        is_match, distance = verify_voice(embedding1, embedding2, request.threshold)
        
        return VerifyResponse(
            success=True,
            is_match=is_match,
            distance=distance,
            threshold=request.threshold
        )
        
    except Exception as e:
        logger.error(f"Verification failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/verify-audio", response_model=VerifyResponse)
async def verify_audio_files(
    audio1: UploadFile = File(..., description="First audio file (enrolled)"),
    audio2: UploadFile = File(..., description="Second audio file (test)"),
    threshold: float = Form(default=0.8, description="Verification threshold")
):
    """
    Verify if two audio files belong to the same speaker.
    
    Extracts embeddings and compares using cosine distance.
    """
    temp_paths = []
    try:
        # Read audio bytes
        audio1_bytes = await audio1.read()
        audio2_bytes = await audio2.read()
        
        # Extract embeddings
        embedding1, path1 = extract_embedding_from_bytes(audio1_bytes, audio1.filename)
        temp_paths.append(path1)
        
        embedding2, path2 = extract_embedding_from_bytes(audio2_bytes, audio2.filename)
        temp_paths.append(path2)
        
        # Verify
        is_match, distance = verify_voice(embedding1, embedding2, threshold)
        
        return VerifyResponse(
            success=True,
            is_match=is_match,
            distance=distance,
            threshold=threshold
        )
        
    except Exception as e:
        logger.error(f"Audio verification failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        for path in temp_paths:
            cleanup_temp_file(path)
