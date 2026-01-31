"""
Banking Service - Redis Cache and Session Management
"""
import json
from typing import Optional, Any
from datetime import datetime, timedelta

import redis.asyncio as redis
from loguru import logger

from app.config import get_settings

settings = get_settings()


class DateTimeEncoder(json.JSONEncoder):
    """Custom JSON encoder for datetime objects"""
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)

# Global Redis client
_redis: redis.Redis = None


async def connect_to_redis():
    """Connect to Redis"""
    global _redis
    
    logger.info(f"Connecting to Redis at {settings.REDIS_URL}...")
    
    _redis = redis.from_url(
        settings.REDIS_URL,
        db=settings.REDIS_DB,
        encoding="utf-8",
        decode_responses=True
    )
    
    # Test connection
    await _redis.ping()
    
    logger.info("Connected to Redis")


async def close_redis_connection():
    """Close Redis connection"""
    global _redis
    
    if _redis:
        await _redis.close()
        logger.info("Redis connection closed")


def get_redis() -> redis.Redis:
    """Get Redis client instance"""
    return _redis


# Session Management Functions

async def set_session(session_id: str, data: dict, ttl: int = None) -> bool:
    """
    Store session data in Redis
    
    Args:
        session_id: Unique session identifier (typically JWT token ID)
        data: Session data to store
        ttl: Time to live in seconds (default from settings)
    """
    try:
        ttl = ttl or settings.SESSION_CACHE_TTL
        key = f"session:{session_id}"
        await _redis.setex(key, ttl, json.dumps(data))
        return True
    except Exception as e:
        logger.error(f"Failed to set session: {e}")
        return False


async def get_session(session_id: str) -> Optional[dict]:
    """
    Retrieve session data from Redis
    """
    try:
        key = f"session:{session_id}"
        data = await _redis.get(key)
        return json.loads(data) if data else None
    except Exception as e:
        logger.error(f"Failed to get session: {e}")
        return None


async def delete_session(session_id: str) -> bool:
    """
    Delete session from Redis
    """
    try:
        key = f"session:{session_id}"
        await _redis.delete(key)
        return True
    except Exception as e:
        logger.error(f"Failed to delete session: {e}")
        return False


async def update_session(session_id: str, data: dict) -> bool:
    """
    Update session data (extends TTL)
    """
    return await set_session(session_id, data)


# OTP Management Functions

async def store_otp(user_email: str, otp_data: dict) -> bool:
    """
    Store OTP data with short TTL
    
    Args:
        user_email: User's email
        otp_data: Dict containing otp_digits, otp_text, timestamp
    """
    try:
        key = f"otp:{user_email}"
        await _redis.setex(key, settings.OTP_EXPIRY_SECONDS, json.dumps(otp_data))
        return True
    except Exception as e:
        logger.error(f"Failed to store OTP: {e}")
        return False


async def get_otp(user_email: str) -> Optional[dict]:
    """
    Retrieve OTP data for user
    """
    try:
        key = f"otp:{user_email}"
        data = await _redis.get(key)
        return json.loads(data) if data else None
    except Exception as e:
        logger.error(f"Failed to get OTP: {e}")
        return None


async def delete_otp(user_email: str) -> bool:
    """
    Delete OTP after use or expiry
    """
    try:
        key = f"otp:{user_email}"
        await _redis.delete(key)
        return True
    except Exception as e:
        logger.error(f"Failed to delete OTP: {e}")
        return False


# User Profile Cache Functions

async def cache_user_profile(email: str, profile: dict, ttl: int = None) -> bool:
    """
    Cache user profile for quick access
    """
    try:
        ttl = ttl or settings.SESSION_CACHE_TTL
        key = f"user:{email}"
        await _redis.setex(key, ttl, json.dumps(profile, cls=DateTimeEncoder))
        return True
    except Exception as e:
        logger.error(f"Failed to cache user profile: {e}")
        return False


async def get_cached_user_profile(email: str) -> Optional[dict]:
    """
    Get cached user profile
    """
    try:
        key = f"user:{email}"
        data = await _redis.get(key)
        return json.loads(data) if data else None
    except Exception as e:
        logger.error(f"Failed to get cached user profile: {e}")
        return None


async def invalidate_user_cache(email: str) -> bool:
    """
    Invalidate user cache (e.g., after balance update)
    """
    try:
        key = f"user:{email}"
        await _redis.delete(key)
        return True
    except Exception as e:
        logger.error(f"Failed to invalidate user cache: {e}")
        return False
