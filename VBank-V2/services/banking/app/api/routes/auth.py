"""
Banking Service — Authentication routes (register, login, verify-biometrics).
"""
import asyncio

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, status
from loguru import logger

from app.config import get_settings
from app.api.schemas import TokenResponse, AuthResult
from app.core.biometric_client import (
    extract_voice_embedding,
    extract_face_embedding,
    verify_voice,
    verify_face,
)
from app.db.repository import create_user, get_user_by_email, user_exists
from app.core.auth import create_user_session
from app.db.redis_client import check_rate_limit
from app.utils.validation import read_and_validate_upload

settings = get_settings()
router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


# ── Register ────────────────────────────────────────────────────────────────

@router.post(
    "/register",
    response_model=TokenResponse,
    summary="Register with voice + face biometrics",
    description="""
Creates a new account by enrolling voice and face biometrics.

**Flow:** audio & face image → embedding extraction (voice-auth + face-auth services)
→ store in MongoDB → return JWT.

- Initial balance: $10,000
- JWT valid for 24 h
""",
)
async def register(
    email: str = Form(..., description="Unique email"),
    user_id: str = Form(..., description="Unique user-ID (3-50 chars)"),
    audio: UploadFile = File(..., description="Voice sample (3-10 s)"),
    face_image: UploadFile = File(..., description="Front-facing face photo"),
):
    allowed, retry_after = await check_rate_limit(
        key=f"register:{email.lower()}",
        limit=settings.LOGIN_RATE_LIMIT_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many attempts. Retry after {retry_after}s")

    if await user_exists(email):
        raise HTTPException(status_code=400, detail="Email already registered")

    audio_bytes = await read_and_validate_upload(
        audio,
        field_name="audio",
        allowed_mime_types=settings.get_allowed_audio_mime_types(),
        max_bytes=settings.MAX_AUDIO_FILE_BYTES,
    )
    face_bytes = await read_and_validate_upload(
        face_image,
        field_name="face_image",
        allowed_mime_types=settings.get_allowed_image_mime_types(),
        max_bytes=settings.MAX_IMAGE_FILE_BYTES,
    )

    logger.info(f"Registering {email} …")

    # Extract embeddings in parallel via HTTP
    voice_result, face_result = await asyncio.gather(
        extract_voice_embedding(audio_bytes),
        extract_face_embedding(face_bytes),
    )

    if not voice_result.get("success"):
        raise HTTPException(status_code=400, detail=f"Voice enrollment failed: {voice_result.get('error', 'unknown')}")
    if not face_result.get("success"):
        raise HTTPException(status_code=400, detail=f"Face enrollment failed: {face_result.get('error', 'unknown')}")

    user = await create_user(
        email=email,
        user_id=user_id,
        voice_embedding=voice_result["embedding"],
        voice_embedding_shape=voice_result["embedding_shape"],
        voice_embedding_version=voice_result["embedding_version"],
        face_embedding=face_result["embedding"],
        face_embedding_shape=face_result["embedding_shape"],
        face_embedding_version=face_result["embedding_version"],
    )

    token, expires_in = await create_user_session(email, user_id, user["balance"])
    logger.info(f"Registered {email}")

    return TokenResponse(access_token=token, expires_in=expires_in, user_id=user_id, email=email)


# ── Login ───────────────────────────────────────────────────────────────────

@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login with voice + face verification",
    description="""
Dual biometric authentication.

1. Audio → extract embedding → cosine-distance verify against enrolled voice.
2. Image → extract encoding → Euclidean-distance verify against enrolled face.
3. Both must pass → JWT issued.
""",
)
async def login(
    email: str = Form(...),
    audio: UploadFile = File(..., description="Voice sample"),
    face_image: UploadFile = File(..., description="Face photo"),
):
    allowed, retry_after = await check_rate_limit(
        key=f"login:{email.lower()}",
        limit=settings.LOGIN_RATE_LIMIT_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many attempts. Retry after {retry_after}s")

    user = await get_user_by_email(email, use_cache=False)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    audio_bytes = await read_and_validate_upload(
        audio,
        field_name="audio",
        allowed_mime_types=settings.get_allowed_audio_mime_types(),
        max_bytes=settings.MAX_AUDIO_FILE_BYTES,
    )
    face_bytes = await read_and_validate_upload(
        face_image,
        field_name="face_image",
        allowed_mime_types=settings.get_allowed_image_mime_types(),
        max_bytes=settings.MAX_IMAGE_FILE_BYTES,
    )

    logger.info(f"Login attempt: {email}")

    voice_result, face_result = await asyncio.gather(
        verify_voice(
            stored_embedding=user["voice_embedding"],
            stored_shape=user["voice_embedding_shape"],
            test_audio_bytes=audio_bytes,
            threshold=settings.VOICE_VERIFY_THRESHOLD,
        ),
        verify_face(
            stored_embedding=user["face_embedding"],
            stored_shape=user["face_embedding_shape"],
            test_image_bytes=face_bytes,
            tolerance=settings.FACE_VERIFY_TOLERANCE,
        ),
    )

    voice_ok = voice_result.get("success") and voice_result.get("is_match")
    face_ok = face_result.get("success") and face_result.get("is_match")

    if not voice_ok:
        raise HTTPException(
            status_code=401,
            detail=f"Voice verification failed (distance: {voice_result.get('distance', 'N/A')})",
        )
    if not face_ok:
        raise HTTPException(
            status_code=401,
            detail=f"Face verification failed (distance: {face_result.get('distance', 'N/A')})",
        )

    token, expires_in = await create_user_session(email, user["user_id"], user["balance"])
    logger.info(f"Login OK: {email}")
    return TokenResponse(access_token=token, expires_in=expires_in, user_id=user["user_id"], email=email)


# ── Verify biometrics (testing / step-up) ───────────────────────────────────

@router.post(
    "/verify-biometrics",
    response_model=AuthResult,
    summary="Test biometric match without creating session",
)
async def verify_biometrics(
    email: str = Form(...),
    audio: UploadFile = File(None),
    face_image: UploadFile = File(None),
):
    user = await get_user_by_email(email, use_cache=False)
    if not user:
        return AuthResult(success=False, error="User not found")

    tasks, types = [], []
    if audio:
        ab = await audio.read()
        if ab:
            tasks.append(verify_voice(user["voice_embedding"], user["voice_embedding_shape"], test_audio_bytes=ab))
            types.append("voice")
    if face_image:
        fb = await face_image.read()
        if fb:
            tasks.append(verify_face(user["face_embedding"], user["face_embedding_shape"], test_image_bytes=fb))
            types.append("face")

    if not tasks:
        return AuthResult(success=False, error="No biometric data provided")

    results = await asyncio.gather(*tasks)
    voice_match = voice_dist = face_match = face_dist = None
    for i, r in enumerate(results):
        if types[i] == "voice":
            voice_match = r.get("success") and r.get("is_match")
            voice_dist = r.get("distance")
        else:
            face_match = r.get("success") and r.get("is_match")
            face_dist = r.get("distance")

    ok = all(m for m in [voice_match, face_match] if m is not None)
    return AuthResult(success=ok, voice_match=voice_match, voice_distance=voice_dist, face_match=face_match, face_distance=face_dist)
