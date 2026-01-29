"""
Banking Service - Authentication Routes (Registration & Login)
"""
import asyncio
from typing import Optional

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, status
from loguru import logger

from app.config import get_settings
from app.models import TokenResponse, AuthResult
from app.message_queue import mq_client
from app.repository import create_user, get_user_by_email, user_exists
from app.auth import create_user_session

settings = get_settings()
router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse)
async def register(
    email: str = Form(..., description="User email"),
    user_id: str = Form(..., description="Unique user ID for transfers"),
    audio: UploadFile = File(..., description="Voice sample for enrollment"),
    face_image: UploadFile = File(..., description="Face image for enrollment")
):
    """
    Register new user with biometric enrollment.
    
    Extracts voice and face embeddings and stores them for future authentication.
    """
    # Check if user exists
    if await user_exists(email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists"
        )
    
    # Read files
    audio_bytes = await audio.read()
    face_bytes = await face_image.read()
    
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty audio file")
    if len(face_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty face image")
    
    logger.info(f"Registering user: {email}")
    
    # Extract embeddings in parallel via RabbitMQ
    try:
        voice_task = asyncio.create_task(mq_client.extract_voice_embedding(audio_bytes))
        face_task = asyncio.create_task(mq_client.extract_face_embedding(face_bytes))
        
        voice_result, face_result = await asyncio.gather(voice_task, face_task)
    except TimeoutError as e:
        logger.error(f"Embedding extraction timeout: {e}")
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Biometric service timeout"
        )
    except Exception as e:
        logger.error(f"Embedding extraction failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Biometric service unavailable"
        )
    
    # Check results
    if not voice_result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Voice embedding extraction failed: {voice_result.get('error')}"
        )
    
    if not face_result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Face embedding extraction failed: {face_result.get('error')}"
        )
    
    # Create user
    user = await create_user(
        email=email,
        user_id=user_id,
        voice_embedding=voice_result["embedding"],
        voice_embedding_shape=voice_result["embedding_shape"],
        voice_embedding_version=voice_result["embedding_version"],
        face_embedding=face_result["embedding"],
        face_embedding_shape=face_result["embedding_shape"],
        face_embedding_version=face_result["embedding_version"]
    )
    
    # Create session
    token, expires_in = await create_user_session(
        email=email,
        user_id=user_id,
        balance=user["balance"]
    )
    
    logger.info(f"User registered successfully: {email}")
    
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user_id=user_id,
        email=email
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    email: str = Form(..., description="User email"),
    audio: UploadFile = File(..., description="Voice sample for verification"),
    face_image: UploadFile = File(..., description="Face image for verification")
):
    """
    Authenticate user with biometric verification.
    
    Verifies voice and face against stored embeddings.
    """
    # Get user
    user = await get_user_by_email(email, use_cache=False)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Read files
    audio_bytes = await audio.read()
    face_bytes = await face_image.read()
    
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty audio file")
    if len(face_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty face image")
    
    logger.info(f"Login attempt: {email}")
    
    # Verify biometrics in parallel
    try:
        voice_task = asyncio.create_task(
            mq_client.verify_voice(
                stored_embedding=user["voice_embedding"],
                stored_shape=user["voice_embedding_shape"],
                test_audio_bytes=audio_bytes,
                threshold=settings.VOICE_VERIFY_THRESHOLD
            )
        )
        
        face_task = asyncio.create_task(
            mq_client.verify_face(
                stored_embedding=user["face_embedding"],
                stored_shape=user["face_embedding_shape"],
                test_image_bytes=face_bytes,
                tolerance=settings.FACE_VERIFY_TOLERANCE
            )
        )
        
        voice_result, face_result = await asyncio.gather(voice_task, face_task)
    except TimeoutError:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Biometric verification timeout"
        )
    except Exception as e:
        logger.error(f"Verification failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Biometric service unavailable"
        )
    
    # Check results
    voice_match = voice_result.get("success") and voice_result.get("is_match")
    face_match = face_result.get("success") and face_result.get("is_match")
    
    logger.info(f"Login verification - voice: {voice_match}, face: {face_match}")
    
    if not voice_match:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Voice verification failed (distance: {voice_result.get('distance', 'N/A')})"
        )
    
    if not face_match:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Face verification failed (distance: {face_result.get('distance', 'N/A')})"
        )
    
    # Create session
    token, expires_in = await create_user_session(
        email=email,
        user_id=user["user_id"],
        balance=user["balance"]
    )
    
    logger.info(f"Login successful: {email}")
    
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user_id=user["user_id"],
        email=email
    )


@router.post("/verify-biometrics", response_model=AuthResult)
async def verify_biometrics(
    email: str = Form(...),
    audio: UploadFile = File(None),
    face_image: UploadFile = File(None)
):
    """
    Verify biometrics without creating session.
    
    Useful for step-up authentication or testing.
    """
    user = await get_user_by_email(email, use_cache=False)
    
    if not user:
        return AuthResult(success=False, error="User not found")
    
    voice_match = None
    voice_distance = None
    face_match = None
    face_distance = None
    
    tasks = []
    task_types = []
    
    # Voice verification
    if audio:
        audio_bytes = await audio.read()
        if audio_bytes:
            tasks.append(mq_client.verify_voice(
                stored_embedding=user["voice_embedding"],
                stored_shape=user["voice_embedding_shape"],
                test_audio_bytes=audio_bytes
            ))
            task_types.append("voice")
    
    # Face verification
    if face_image:
        face_bytes = await face_image.read()
        if face_bytes:
            tasks.append(mq_client.verify_face(
                stored_embedding=user["face_embedding"],
                stored_shape=user["face_embedding_shape"],
                test_image_bytes=face_bytes
            ))
            task_types.append("face")
    
    if not tasks:
        return AuthResult(success=False, error="No biometric data provided")
    
    try:
        results = await asyncio.gather(*tasks)
        
        for i, result in enumerate(results):
            if task_types[i] == "voice":
                voice_match = result.get("success") and result.get("is_match")
                voice_distance = result.get("distance")
            else:
                face_match = result.get("success") and result.get("is_match")
                face_distance = result.get("distance")
        
        # Success if all provided biometrics match
        success = all(
            match for match in [voice_match, face_match] if match is not None
        )
        
        return AuthResult(
            success=success,
            voice_match=voice_match,
            voice_distance=voice_distance,
            face_match=face_match,
            face_distance=face_distance
        )
        
    except Exception as e:
        logger.error(f"Biometric verification error: {e}")
        return AuthResult(success=False, error=str(e))
