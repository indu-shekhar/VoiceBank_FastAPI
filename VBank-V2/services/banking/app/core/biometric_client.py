"""
Banking Service — HTTP client for voice-auth & face-auth microservices.

Replaces the old RabbitMQ message-queue approach with direct HTTP calls,
which plays nicely with Docker Compose networking and is much simpler to
operate and debug.
"""
import base64

import httpx
from loguru import logger

from app.config import get_settings

settings = get_settings()

# Shared async client — reused across the app lifetime
_http_client: httpx.AsyncClient = None


async def start_http_client():
    global _http_client
    _http_client = httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=10.0))
    logger.info("Biometric HTTP client started")


async def stop_http_client():
    global _http_client
    if _http_client:
        await _http_client.aclose()
        logger.info("Biometric HTTP client closed")


def _client() -> httpx.AsyncClient:
    if _http_client is None:
        raise RuntimeError("Biometric HTTP client not initialised — call start_http_client() first")
    return _http_client


# ── Voice Auth helpers ──────────────────────────────────────────────────────

async def extract_voice_embedding(audio_bytes: bytes) -> dict:
    """POST audio to voice-auth /extract-embedding. Returns parsed JSON."""
    url = f"{settings.VOICE_AUTH_SERVICE_URL}/api/v1/extract-embedding"
    try:
        resp = await _client().post(url, files={"audio": ("audio.wav", audio_bytes, "audio/wav")})
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as e:
        detail = e.response.text if e.response else str(e)
        logger.error(f"Voice extract-embedding HTTP {e.response.status_code}: {detail}")
        return {"success": False, "error": f"Voice service error: {detail}"}
    except Exception as e:
        logger.error(f"Voice extract-embedding failed: {e}")
        return {"success": False, "error": f"Voice service unavailable: {e}"}


async def verify_voice(
    stored_embedding: str,
    stored_shape: list,
    test_audio_bytes: bytes = None,
    test_embedding: str = None,
    test_shape: list = None,
    threshold: float = None,
) -> dict:
    """
    Two modes:
      1. If test_audio_bytes → extract embedding first, then verify via /verify.
      2. If test_embedding → call /verify directly.
    """
    # If raw audio provided, extract embedding first
    if test_audio_bytes:
        extract_result = await extract_voice_embedding(test_audio_bytes)
        if not extract_result.get("success"):
            return extract_result
        test_embedding = extract_result["embedding"]
        test_shape = extract_result["embedding_shape"]

    url = f"{settings.VOICE_AUTH_SERVICE_URL}/api/v1/verify"
    payload = {
        "embedding1": stored_embedding,
        "embedding1_shape": stored_shape,
        "embedding2": test_embedding,
        "embedding2_shape": test_shape or [1, 192],
        "threshold": threshold or settings.VOICE_VERIFY_THRESHOLD,
    }
    try:
        resp = await _client().post(url, json=payload)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as e:
        detail = e.response.text if e.response else str(e)
        logger.error(f"Voice verify HTTP {e.response.status_code}: {detail}")
        return {"success": False, "error": f"Voice verification error: {detail}"}
    except Exception as e:
        logger.error(f"Voice verify failed: {e}")
        return {"success": False, "error": f"Voice service unavailable: {e}"}


# ── Face Auth helpers ───────────────────────────────────────────────────────

async def extract_face_embedding(image_bytes: bytes) -> dict:
    url = f"{settings.FACE_AUTH_SERVICE_URL}/api/v1/extract-embedding"
    try:
        resp = await _client().post(url, files={"image": ("face.jpg", image_bytes, "image/jpeg")})
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as e:
        detail = e.response.text if e.response else str(e)
        logger.error(f"Face extract-embedding HTTP {e.response.status_code}: {detail}")
        return {"success": False, "error": f"Face service error: {detail}"}
    except Exception as e:
        logger.error(f"Face extract-embedding failed: {e}")
        return {"success": False, "error": f"Face service unavailable: {e}"}


async def verify_face(
    stored_embedding: str,
    stored_shape: list,
    test_image_bytes: bytes = None,
    test_embedding: str = None,
    test_shape: list = None,
    tolerance: float = None,
) -> dict:
    if test_image_bytes:
        extract_result = await extract_face_embedding(test_image_bytes)
        if not extract_result.get("success"):
            return extract_result
        test_embedding = extract_result["embedding"]
        test_shape = extract_result["embedding_shape"]

    url = f"{settings.FACE_AUTH_SERVICE_URL}/api/v1/verify"
    payload = {
        "embedding1": stored_embedding,
        "embedding1_shape": stored_shape,
        "embedding2": test_embedding,
        "embedding2_shape": test_shape or [128],
        "tolerance": tolerance or settings.FACE_VERIFY_TOLERANCE,
    }
    try:
        resp = await _client().post(url, json=payload)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as e:
        detail = e.response.text if e.response else str(e)
        logger.error(f"Face verify HTTP {e.response.status_code}: {detail}")
        return {"success": False, "error": f"Face verification error: {detail}"}
    except Exception as e:
        logger.error(f"Face verify failed: {e}")
        return {"success": False, "error": f"Face service unavailable: {e}"}
