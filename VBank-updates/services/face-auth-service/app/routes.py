"""
Face Authentication Service - FastAPI Routes
"""
import base64
from typing import Optional, List

import numpy as np
from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from pydantic import BaseModel
from loguru import logger

from app.config import get_settings
from app.face_processor import (
    extract_face_encoding_from_bytes,
    verify_face,
    detect_faces,
    cleanup_temp_file
)

settings = get_settings()
router = APIRouter(prefix="/api/v1", tags=["Face Authentication"])


# Request/Response Models
class EmbeddingResponse(BaseModel):
    success: bool
    embedding: Optional[str] = None  # Base64 encoded
    embedding_shape: Optional[List[int]] = None
    embedding_version: str = settings.EMBEDDING_VERSION
    error: Optional[str] = None


class VerifyRequest(BaseModel):
    embedding1: str  # Base64 encoded stored embedding
    embedding1_shape: List[int] = [128]
    embedding2: str  # Base64 encoded test embedding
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


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    return HealthResponse(
        status="healthy",
        service=settings.SERVICE_NAME,
        version="1.0.0"
    )


@router.post("/extract-embedding", response_model=EmbeddingResponse)
async def extract_embedding_endpoint(
    image: UploadFile = File(..., description="Face image to extract embedding from")
):
    """
    Extract 128-dimensional face encoding from image.
    
    Requires exactly one face in the image.
    """
    temp_path = None
    try:
        # Read image bytes
        image_bytes = await image.read()
        
        if len(image_bytes) == 0:
            raise HTTPException(status_code=400, detail="Empty image file")
        
        logger.info(f"Extracting face embedding from {image.filename}, size: {len(image_bytes)} bytes")
        
        # Extract encoding
        encoding, temp_path = extract_face_encoding_from_bytes(image_bytes, image.filename)
        
        if encoding is None:
            return EmbeddingResponse(
                success=False,
                error="No face detected in image"
            )
        
        # Encode to base64 for transport
        embedding_b64 = base64.b64encode(encoding.astype(np.float64).tobytes()).decode()
        
        return EmbeddingResponse(
            success=True,
            embedding=embedding_b64,
            embedding_shape=list(encoding.shape),
            embedding_version=settings.EMBEDDING_VERSION
        )
        
    except Exception as e:
        logger.error(f"Face embedding extraction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        if temp_path:
            cleanup_temp_file(temp_path)


@router.post("/verify", response_model=VerifyResponse)
async def verify_embeddings(request: VerifyRequest):
    """
    Verify if two face embeddings belong to the same person.
    
    Uses Euclidean distance with configurable tolerance.
    """
    try:
        # Decode embeddings
        emb1_bytes = base64.b64decode(request.embedding1)
        encoding1 = np.frombuffer(emb1_bytes, dtype=np.float64).reshape(request.embedding1_shape)
        
        emb2_bytes = base64.b64decode(request.embedding2)
        encoding2 = np.frombuffer(emb2_bytes, dtype=np.float64).reshape(request.embedding2_shape)
        
        # Verify
        is_match, distance = verify_face(encoding1, encoding2, request.tolerance)
        
        return VerifyResponse(
            success=True,
            is_match=is_match,
            distance=distance,
            tolerance=request.tolerance
        )
        
    except Exception as e:
        logger.error(f"Face verification failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/verify-image", response_model=VerifyResponse)
async def verify_images(
    image1: UploadFile = File(..., description="First face image (enrolled)"),
    image2: UploadFile = File(..., description="Second face image (test)"),
    tolerance: float = Form(default=0.6, description="Verification tolerance")
):
    """
    Verify if two images show the same person.
    
    Extracts face encodings and compares using Euclidean distance.
    """
    temp_paths = []
    try:
        # Read image bytes
        image1_bytes = await image1.read()
        image2_bytes = await image2.read()
        
        # Extract encodings
        encoding1, path1 = extract_face_encoding_from_bytes(image1_bytes, image1.filename)
        temp_paths.append(path1)
        
        encoding2, path2 = extract_face_encoding_from_bytes(image2_bytes, image2.filename)
        temp_paths.append(path2)
        
        if encoding1 is None or encoding2 is None:
            return VerifyResponse(
                success=False,
                tolerance=tolerance,
                error="Could not detect face in one or both images"
            )
        
        # Verify
        is_match, distance = verify_face(encoding1, encoding2, tolerance)
        
        return VerifyResponse(
            success=True,
            is_match=is_match,
            distance=distance,
            tolerance=tolerance
        )
        
    except Exception as e:
        logger.error(f"Face image verification failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        for path in temp_paths:
            cleanup_temp_file(path)


@router.post("/detect", response_model=DetectResponse)
async def detect_faces_endpoint(
    image: UploadFile = File(..., description="Image to detect faces in")
):
    """
    Detect all faces in an image.
    
    Returns bounding box coordinates for each detected face.
    """
    temp_path = None
    try:
        from pathlib import Path
        import uuid
        
        # Read and save image
        image_bytes = await image.read()
        
        temp_dir = Path("/tmp/face-auth")
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_path = str(temp_dir / f"{uuid.uuid4()[:8]}_detect.jpg")
        
        with open(temp_path, "wb") as f:
            f.write(image_bytes)
        
        # Detect faces
        faces = detect_faces(temp_path)
        
        return DetectResponse(
            success=True,
            faces=[FaceLocation(**f) for f in faces],
            count=len(faces)
        )
        
    except Exception as e:
        logger.error(f"Face detection failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        if temp_path:
            cleanup_temp_file(temp_path)
