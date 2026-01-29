"""
Banking Service - JWT Authentication Utilities
"""
from datetime import datetime, timedelta
from typing import Optional
import uuid

from jose import JWTError, jwt
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from loguru import logger

from app.config import get_settings
from app.redis_client import get_session, set_session, delete_session

settings = get_settings()

# Security scheme
security = HTTPBearer()


def create_access_token(
    email: str,
    user_id: str,
    additional_claims: dict = None
) -> tuple[str, str, datetime]:
    """
    Create JWT access token
    
    Returns:
        Tuple of (token, jti, expiry_datetime)
    """
    jti = str(uuid.uuid4())
    expire = datetime.utcnow() + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    
    payload = {
        "sub": email,
        "user_id": user_id,
        "jti": jti,
        "exp": expire,
        "iat": datetime.utcnow()
    }
    
    if additional_claims:
        payload.update(additional_claims)
    
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    
    return token, jti, expire


def decode_token(token: str) -> dict:
    """
    Decode and validate JWT token
    
    Returns:
        Token payload dict
        
    Raises:
        HTTPException if token is invalid
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except JWTError as e:
        logger.warning(f"JWT decode failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    FastAPI dependency to get current authenticated user
    
    Returns:
        User info dict from token and session
    """
    token = credentials.credentials
    
    # Decode token
    payload = decode_token(token)
    
    email = payload.get("sub")
    user_id = payload.get("user_id")
    jti = payload.get("jti")
    
    if not email or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )
    
    # Check session in Redis (optional, for revocation support)
    session = await get_session(jti)
    
    # Even if session doesn't exist in Redis, token is still valid
    # Session is used for additional data and explicit revocation
    
    return {
        "email": email,
        "user_id": user_id,
        "jti": jti,
        "session": session
    }


async def create_user_session(
    email: str,
    user_id: str,
    balance: float = None
) -> tuple[str, int]:
    """
    Create access token and store session in Redis
    
    Returns:
        Tuple of (token, expires_in_seconds)
    """
    token, jti, expire = create_access_token(email, user_id)
    
    # Store session data in Redis
    session_data = {
        "email": email,
        "user_id": user_id,
        "balance": balance,
        "created_at": datetime.utcnow().isoformat(),
        "verified_at": datetime.utcnow().isoformat()  # Biometric verification timestamp
    }
    
    await set_session(jti, session_data)
    
    expires_in = int((expire - datetime.utcnow()).total_seconds())
    
    return token, expires_in


async def invalidate_session(jti: str) -> bool:
    """
    Invalidate a session (logout)
    """
    return await delete_session(jti)
