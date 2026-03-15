"""
Banking Service — Configuration
"""
from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    SERVICE_NAME: str = "banking-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8003
    DEBUG: bool = False

    # MongoDB
    MONGODB_URL: str = "mongodb://admin:voicebank_secret_2024@mongodb:27017/voicebank?authSource=admin"
    MONGODB_DATABASE: str = "voicebank"

    # Redis
    REDIS_URL: str = "redis://redis:6379/0"
    REDIS_DB: int = 0

    # JWT
    JWT_SECRET_KEY: str = "vbank-v2-super-secret-jwt-key-must-be-32-characters-long!!"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 h

    # OTP
    OTP_LENGTH: int = 4
    OTP_EXPIRY_SECONDS: int = 60

    # Biometric service URLs (Docker internal)
    VOICE_AUTH_SERVICE_URL: str = "http://voice-auth:8001"
    FACE_AUTH_SERVICE_URL: str = "http://face-auth:8002"

    # Verification thresholds
    VOICE_VERIFY_THRESHOLD: float = 0.75
    VOICE_VERIFY_THRESHOLD_OTP: float = 0.85
    FACE_VERIFY_TOLERANCE: float = 0.6

    # Defaults
    DEFAULT_BALANCE: float = 10000.0
    SESSION_CACHE_TTL: int = 86400          # 24 h
    PENDING_TX_TTL: int = 300               # 5 min

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()
