"""
Banking Service — Redis for sessions, OTP, and caching.
"""
import json
from typing import Optional
from datetime import datetime

import redis.asyncio as aioredis
from loguru import logger

from app.config import get_settings

settings = get_settings()


class _SafeEncoder(json.JSONEncoder):
    """Handles datetime, ObjectId, and other non-serializable types."""
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        # Handle bson ObjectId without importing bson
        if hasattr(obj, '__str__') and type(obj).__name__ == 'ObjectId':
            return str(obj)
        return super().default(obj)


_redis: aioredis.Redis = None


async def connect_to_redis():
    global _redis
    logger.info("Connecting to Redis …")
    _redis = aioredis.from_url(settings.REDIS_URL, db=settings.REDIS_DB, encoding="utf-8", decode_responses=True)
    await _redis.ping()
    logger.info("Redis connected")


async def close_redis_connection():
    global _redis
    if _redis:
        await _redis.close()
        logger.info("Redis disconnected")


def get_redis() -> aioredis.Redis:
    return _redis


# ── Sessions ────────────────────────────────────────────────────────────────

async def set_session(session_id: str, data: dict, ttl: int = None) -> bool:
    try:
        await _redis.setex(f"session:{session_id}", ttl or settings.SESSION_CACHE_TTL, json.dumps(data, cls=_SafeEncoder))
        return True
    except Exception as e:
        logger.error(f"set_session failed: {e}")
        return False


async def get_session(session_id: str) -> Optional[dict]:
    try:
        raw = await _redis.get(f"session:{session_id}")
        return json.loads(raw) if raw else None
    except Exception as e:
        logger.error(f"get_session failed: {e}")
        return None


async def delete_session(session_id: str) -> bool:
    try:
        await _redis.delete(f"session:{session_id}")
        return True
    except Exception as e:
        logger.error(f"delete_session failed: {e}")
        return False


# ── OTP ─────────────────────────────────────────────────────────────────────

async def store_otp(email: str, otp_data: dict) -> bool:
    try:
        await _redis.setex(f"otp:{email}", settings.OTP_EXPIRY_SECONDS, json.dumps(otp_data))
        return True
    except Exception as e:
        logger.error(f"store_otp failed: {e}")
        return False


async def get_otp(email: str) -> Optional[dict]:
    try:
        raw = await _redis.get(f"otp:{email}")
        return json.loads(raw) if raw else None
    except Exception as e:
        logger.error(f"get_otp failed: {e}")
        return None


async def delete_otp(email: str) -> bool:
    try:
        await _redis.delete(f"otp:{email}")
        return True
    except Exception as e:
        logger.error(f"delete_otp failed: {e}")
        return False


# ── User cache ──────────────────────────────────────────────────────────────

async def cache_user_profile(email: str, profile: dict, ttl: int = None) -> bool:
    try:
        await _redis.setex(f"user:{email}", ttl or settings.SESSION_CACHE_TTL, json.dumps(profile, cls=_SafeEncoder))
        return True
    except Exception as e:
        logger.error(f"cache_user_profile failed: {e}")
        return False


async def get_cached_user_profile(email: str) -> Optional[dict]:
    try:
        raw = await _redis.get(f"user:{email}")
        return json.loads(raw) if raw else None
    except Exception as e:
        logger.error(f"get_cached_user_profile failed: {e}")
        return None


async def invalidate_user_cache(email: str) -> bool:
    try:
        await _redis.delete(f"user:{email}")
        return True
    except Exception as e:
        logger.error(f"invalidate_user_cache failed: {e}")
        return False
