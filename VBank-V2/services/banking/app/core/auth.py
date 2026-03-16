"""
Banking Service — JWT token creation, decoding, and session management.
"""
import uuid
from datetime import datetime, timedelta
from typing import Optional

from jose import JWTError, jwt
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from loguru import logger

from app.config import get_settings
from app.db.redis_client import get_session, set_session, delete_session

settings = get_settings()
security = HTTPBearer()


def create_access_token(email: str, user_id: str) -> tuple[str, str, datetime]:
    """Return (token, jti, expiry)."""
    jti = str(uuid.uuid4())
    expire = datetime.utcnow() + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": email,
        "user_id": user_id,
        "jti": jti,
        "exp": expire,
        "iat": datetime.utcnow(),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expire


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError as e:
        logger.warning(f"JWT decode failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """FastAPI dependency — returns user info dict."""
    payload = decode_token(credentials.credentials)
    email = payload.get("sub")
    user_id = payload.get("user_id")
    jti = payload.get("jti")

    if not email or not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    session = await get_session(jti)
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or revoked")

    if session.get("email") != email or session.get("user_id") != user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session/token mismatch")

    return {"email": email, "user_id": user_id, "jti": jti, "session": session}


async def create_user_session(email: str, user_id: str, balance: float = None) -> tuple[str, int]:
    """Create JWT + Redis session. Returns (token, expires_in_seconds)."""
    token, jti, expire = create_access_token(email, user_id)
    session_data = {
        "email": email,
        "user_id": user_id,
        "balance": balance,
        "created_at": datetime.utcnow().isoformat(),
    }
    await set_session(jti, session_data)
    return token, int((expire - datetime.utcnow()).total_seconds())


async def invalidate_session(jti: str) -> bool:
    return await delete_session(jti)
