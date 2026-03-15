"""
Voice Authentication Service — API Routes
"""
import base64

import numpy as np
from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from loguru import logger

from app.config import get_settings
from app.api.schemas import (
    EmbeddingResponse,
    VerifyRequest,
    VerifyResponse,
    HealthResponse,
)
from app.core.voice_processor import (
    extract_embedding_from_bytes,
    verify_voice,
    cleanup_temp_file,
)

settings = get_settings()
router = APIRouter(prefix="/api/v1", tags=["Voice Authentication"])


# ── Health ──────────────────────────────────────────────────────────────────
@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="healthy",
        service=settings.SERVICE_NAME,
        version="2.0.0",
        embedding_model=settings.EMBEDDING_MODEL,
    )


# ── Extract embedding ──────────────────────────────────────────────────────
@router.post("/extract-embedding", response_model=EmbeddingResponse)
async def extract_embedding_endpoint(
    audio: UploadFile = File(..., description="Audio file (WAV / WebM / mp3 …)")
):
    """Extract 192-dim ECAPA-TDNN speaker embedding from audio."""
    temp_path = None
    try:
        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Empty audio file")

        logger.info(f"extract-embedding  file={audio.filename}  bytes={len(audio_bytes)}")

        embedding, temp_path = extract_embedding_from_bytes(audio_bytes, audio.filename)
        emb_b64 = base64.b64encode(embedding.astype(np.float32).tobytes()).decode()

        return EmbeddingResponse(
            success=True,
            embedding=emb_b64,
            embedding_shape=list(embedding.shape),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"extract-embedding failed: {e}")
        raise HTTPException(status_code=500, detail=f"Embedding extraction failed: {e}")
    finally:
        if temp_path:
            cleanup_temp_file(temp_path)


# ── Verify (embeddings) ───────────────────────────────────────────────────
@router.post("/verify", response_model=VerifyResponse)
async def verify_embeddings(request: VerifyRequest):
    """Compare two base64-encoded embeddings via cosine distance."""
    try:
        emb1 = np.frombuffer(base64.b64decode(request.embedding1), dtype=np.float32).reshape(
            request.embedding1_shape
        )
        emb2 = np.frombuffer(base64.b64decode(request.embedding2), dtype=np.float32).reshape(
            request.embedding2_shape
        )
        is_match, distance = verify_voice(emb1, emb2, request.threshold)
        return VerifyResponse(success=True, is_match=is_match, distance=distance, threshold=request.threshold)
    except Exception as e:
        logger.error(f"verify failed: {e}")
        raise HTTPException(status_code=500, detail=f"Verification failed: {e}")


# ── Verify (audio files) ──────────────────────────────────────────────────
@router.post("/verify-audio", response_model=VerifyResponse)
async def verify_audio_files(
    audio1: UploadFile = File(..., description="Enrolled audio"),
    audio2: UploadFile = File(..., description="Test audio"),
    threshold: float = Form(default=0.75, description="Cosine-distance threshold"),
):
    """Extract embeddings from two audio files and compare."""
    temp_paths: list[str] = []
    try:
        bytes1 = await audio1.read()
        bytes2 = await audio2.read()

        emb1, p1 = extract_embedding_from_bytes(bytes1, audio1.filename)
        temp_paths.append(p1)
        emb2, p2 = extract_embedding_from_bytes(bytes2, audio2.filename)
        temp_paths.append(p2)

        is_match, distance = verify_voice(emb1, emb2, threshold)
        return VerifyResponse(success=True, is_match=is_match, distance=distance, threshold=threshold)
    except Exception as e:
        logger.error(f"verify-audio failed: {e}")
        raise HTTPException(status_code=500, detail=f"Audio verification failed: {e}")
    finally:
        for p in temp_paths:
            cleanup_temp_file(p)
