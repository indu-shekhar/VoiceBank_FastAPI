"""
Face Authentication Service — API Routes
"""
import base64
import uuid
from pathlib import Path

import numpy as np
from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from loguru import logger

from app.config import get_settings
from app.api.schemas import (
    EmbeddingResponse,
    VerifyRequest,
    VerifyResponse,
    DetectResponse,
    FaceLocation,
    HealthResponse,
)
from app.core.face_processor import (
    extract_face_encoding_from_bytes,
    verify_face,
    detect_faces,
    cleanup_temp_file,
)

settings = get_settings()
router = APIRouter(prefix="/api/v1", tags=["Face Authentication"])


@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="healthy", service=settings.SERVICE_NAME, version="2.0.0")


@router.post("/extract-embedding", response_model=EmbeddingResponse)
async def extract_embedding_endpoint(
    image: UploadFile = File(..., description="Face image")
):
    """Extract 128-dim face encoding from an image."""
    temp_path = None
    try:
        image_bytes = await image.read()
        if not image_bytes:
            raise HTTPException(status_code=400, detail="Empty image file")

        logger.info(f"extract-embedding  file={image.filename}  bytes={len(image_bytes)}")
        encoding, temp_path = extract_face_encoding_from_bytes(image_bytes, image.filename)

        if encoding is None:
            return EmbeddingResponse(success=False, error="No face detected in image")

        emb_b64 = base64.b64encode(encoding.astype(np.float64).tobytes()).decode()
        return EmbeddingResponse(
            success=True,
            embedding=emb_b64,
            embedding_shape=list(encoding.shape),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"extract-embedding failed: {e}")
        raise HTTPException(status_code=500, detail=f"Face embedding extraction failed: {e}")
    finally:
        if temp_path:
            cleanup_temp_file(temp_path)


@router.post("/verify", response_model=VerifyResponse)
async def verify_embeddings(request: VerifyRequest):
    """Compare two base64-encoded face encodings."""
    try:
        enc1 = np.frombuffer(base64.b64decode(request.embedding1), dtype=np.float64).reshape(
            request.embedding1_shape
        )
        enc2 = np.frombuffer(base64.b64decode(request.embedding2), dtype=np.float64).reshape(
            request.embedding2_shape
        )
        is_match, distance = verify_face(enc1, enc2, request.tolerance)
        return VerifyResponse(success=True, is_match=is_match, distance=distance, tolerance=request.tolerance)
    except Exception as e:
        logger.error(f"verify failed: {e}")
        raise HTTPException(status_code=500, detail=f"Face verification failed: {e}")


@router.post("/verify-image", response_model=VerifyResponse)
async def verify_images(
    image1: UploadFile = File(..., description="Enrolled face"),
    image2: UploadFile = File(..., description="Test face"),
    tolerance: float = Form(default=0.6),
):
    """Compare two face images directly."""
    temp_paths: list[str] = []
    try:
        enc1, p1 = extract_face_encoding_from_bytes(await image1.read(), image1.filename)
        temp_paths.append(p1)
        enc2, p2 = extract_face_encoding_from_bytes(await image2.read(), image2.filename)
        temp_paths.append(p2)

        if enc1 is None or enc2 is None:
            return VerifyResponse(success=False, tolerance=tolerance, error="Face not detected in one or both images")

        is_match, distance = verify_face(enc1, enc2, tolerance)
        return VerifyResponse(success=True, is_match=is_match, distance=distance, tolerance=tolerance)
    except Exception as e:
        logger.error(f"verify-image failed: {e}")
        raise HTTPException(status_code=500, detail=f"Image verification failed: {e}")
    finally:
        for p in temp_paths:
            cleanup_temp_file(p)


@router.post("/detect", response_model=DetectResponse)
async def detect_faces_endpoint(
    image: UploadFile = File(..., description="Image to scan for faces")
):
    """Detect all faces and return bounding boxes."""
    temp_path = None
    try:
        image_bytes = await image.read()
        tmp = Path(settings.TEMP_DIR)
        tmp.mkdir(parents=True, exist_ok=True)
        temp_path = str(tmp / f"{uuid.uuid4().hex[:8]}_detect.jpg")
        with open(temp_path, "wb") as f:
            f.write(image_bytes)

        faces = detect_faces(temp_path)
        return DetectResponse(success=True, faces=[FaceLocation(**f) for f in faces], count=len(faces))
    except Exception as e:
        logger.error(f"detect failed: {e}")
        raise HTTPException(status_code=500, detail=f"Face detection failed: {e}")
    finally:
        if temp_path:
            cleanup_temp_file(temp_path)
