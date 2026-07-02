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
    MONGODB_URL: str = "mongodb://mongodb:27017/voicebank"
    MONGODB_DATABASE: str = "voicebank"

    # Redis
    REDIS_URL: str = "redis://redis:6379/0"
    REDIS_DB: int = 0

    # JWT
    JWT_SECRET_KEY: str = "CHANGE_ME_WITH_ENV_SECRET"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 h

    # CORS
    CORS_ALLOW_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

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
    IDEMPOTENCY_TTL_SECONDS: int = 3600

    # Upload validation
    MAX_AUDIO_FILE_BYTES: int = 5 * 1024 * 1024
    MAX_IMAGE_FILE_BYTES: int = 5 * 1024 * 1024
    ALLOWED_AUDIO_MIME_TYPES: str = "audio/wav,audio/x-wav,audio/mpeg,audio/mp3,audio/ogg,audio/webm,audio/mp4,audio/x-m4a"
    ALLOWED_IMAGE_MIME_TYPES: str = "image/jpeg,image/png,image/webp"

    # Rate limiting
    LOGIN_RATE_LIMIT_ATTEMPTS: int = 5
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 300
    OTP_VERIFY_RATE_LIMIT_ATTEMPTS: int = 5
    OTP_VERIFY_RATE_LIMIT_WINDOW_SECONDS: int = 300

    # Multilingual NLP pipeline (voice-command only; OTP uses Google STT)
    WHISPER_MODEL_SIZE: str = "medium"           # tiny/base/small/medium/large-v3-turbo
    WHISPER_COMPUTE_TYPE: str = "int8"           # int8 for CPU efficiency
    INDIC_TRANS_MODEL: str = "ai4bharat/indictrans2-indic-en-dist-200M"
    NLP_MODEL_CACHE_DIR: str = "/tmp/nlp_models" # overridden by Docker volume mount

    def get_allowed_audio_mime_types(self) -> set[str]:
        return {x.strip().lower() for x in self.ALLOWED_AUDIO_MIME_TYPES.split(",") if x.strip()}

    def get_allowed_image_mime_types(self) -> set[str]:
        return {x.strip().lower() for x in self.ALLOWED_IMAGE_MIME_TYPES.split(",") if x.strip()}

    def get_cors_allow_origins(self) -> list[str]:
        origins = [x.strip() for x in self.CORS_ALLOW_ORIGINS.split(",") if x.strip()]
        return origins or ["http://localhost:3000"]

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()
