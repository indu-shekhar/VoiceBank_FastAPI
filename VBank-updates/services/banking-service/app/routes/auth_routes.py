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


@router.post("/register", response_model=TokenResponse,
    summary="Register New User with Biometric Enrollment",
    description="""
    Creates a new user account with voice and face biometric enrollment.
    
    **Biometric Enrollment Process:**
    1. Extracts 192-dimensional voice embedding using ECAPA-TDNN (SpeechBrain)
    2. Extracts 128-dimensional face embedding using dlib face_recognition
    3. Stores embeddings in MongoDB for future authentication
    
    **Request (multipart/form-data):**
    - `email`: Valid email address (must be unique)
    - `user_id`: Unique identifier for transfers (3-50 chars, alphanumeric + underscore)
    - `audio`: Voice sample recording (recommended: 3-10 seconds of clear speech)
    - `face_image`: Front-facing photo with clear face visibility
    
    **Voice Sample Guidelines:**
    - Speak clearly: "Hello, this is my voice for VoiceBank authentication"
    - Quiet environment recommended
    - 3-10 seconds duration optimal
    
    **Face Image Guidelines:**
    - Look directly at camera
    - Good lighting on face
    - Single face in frame
    
    **Returns:**
    - `access_token`: JWT token for authenticated requests (24h validity)
    - `user_id`: Assigned user ID for receiving transfers
    - `email`: Registered email address
    
    **Initial Balance:** New accounts start with $10,000.00
    
    **Errors:**
    - 400: User with email already exists
    - 400: Voice/face embedding extraction failed
    - 503: Biometric service unavailable
    - 504: Biometric service timeout
    """)
async def register(
    email: str = Form(..., description="User email address (must be unique)"),
    user_id: str = Form(..., description="Unique user ID for receiving transfers (3-50 alphanumeric chars)"),
    audio: UploadFile = File(..., description="Voice sample for enrollment (3-10 seconds recommended)"),
    face_image: UploadFile = File(..., description="Front-facing face photo for enrollment")
):
    """
    Register new user with voice and face biometric enrollment.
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


@router.post("/login", response_model=TokenResponse,
    summary="Authenticate with Voice and Face Biometrics",
    description="""
    Authenticates a user using dual biometric verification (voice + face).
    
    **Authentication Process:**
    1. Retrieves stored embeddings for the email
    2. Extracts voice embedding from provided audio
    3. Extracts face embedding from provided image
    4. Computes cosine distance for voice (threshold: 0.75)
    5. Computes Euclidean distance for face (threshold: 0.6)
    6. Both must match for successful authentication
    
    **Request (multipart/form-data):**
    - `email`: Registered email address
    - `audio`: Voice sample for verification
    - `face_image`: Face photo for verification
    
    **Voice Verification:**
    - Uses same phrase as enrollment for best results
    - Cosine distance threshold: 0.75 (lower = stricter)
    - Short recordings (2-5s) acceptable
    
    **Face Verification:**
    - Face must be clearly visible
    - Euclidean distance threshold: 0.6 (lower = stricter)
    
    **Returns:**
    - `access_token`: JWT token for authenticated requests (24h validity)
    - `user_id`: User's unique identifier
    - `email`: User's email address
    - `expires_in`: Token validity in seconds
    
    **Errors:**
    - 404: User not found
    - 401: Voice verification failed (includes distance metric)
    - 401: Face verification failed (includes distance metric)
    - 503: Biometric service unavailable
    - 504: Biometric service timeout
    """)
async def login(
    email: str = Form(..., description="Registered email address"),
    audio: UploadFile = File(..., description="Voice sample for verification"),
    face_image: UploadFile = File(..., description="Face photo for verification")
):
    """
    Authenticate user with dual biometric verification.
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


@router.post("/verify-biometrics", response_model=AuthResult,
    summary="Verify Biometrics (Testing/Step-up Auth)",
    description="""
    Verifies biometrics without creating a session. Returns detailed match results.
    
    **⚠️ SECURITY WARNING:**
    This endpoint is intended for testing and step-up authentication scenarios.
    In production, implement rate limiting to prevent brute-force attacks.
    
    **Use Cases:**
    - Testing biometric quality before enrollment
    - Step-up authentication for sensitive operations
    - Debugging voice/face matching issues
    
    **Request (multipart/form-data):**
    - `email`: User's email address
    - `audio` (optional): Voice sample to verify
    - `face_image` (optional): Face photo to verify
    
    At least one biometric (audio or face_image) must be provided.
    
    **Returns:**
    - `success`: true if all provided biometrics match
    - `voice_match`: Voice verification result (if audio provided)
    - `voice_distance`: Cosine distance for voice (lower = more similar)
    - `face_match`: Face verification result (if image provided)
    - `face_distance`: Euclidean distance for face (lower = more similar)
    - `error`: Error message if verification failed
    
    **Distance Interpretation:**
    - Voice: < 0.75 = match (cosine distance)
    - Face: < 0.6 = match (Euclidean distance)
    
    **Note:** This endpoint does NOT create a session or return a token.
    Use `/login` for full authentication with session creation.
    """)
async def verify_biometrics(
    email: str = Form(..., description="User's registered email address"),
    audio: UploadFile = File(None, description="Voice sample to verify (optional)"),
    face_image: UploadFile = File(None, description="Face photo to verify (optional)")
):
    """
    Verify biometrics without creating session. For testing and step-up auth.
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
