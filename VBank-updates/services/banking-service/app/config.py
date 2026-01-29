"""
Banking Service Configuration
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Banking Service Settings"""
    
    # Service Configuration
    SERVICE_NAME: str = "banking-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8003
    DEBUG: bool = False
    
    # MongoDB Configuration
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DATABASE: str = "voicebank"
    
    # Redis Configuration
    REDIS_URL: str = "redis://localhost:6379"
    REDIS_DB: int = 0
    
    # JWT Configuration
    JWT_SECRET_KEY: str = "your-super-secret-jwt-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    
    # OTP Configuration
    OTP_LENGTH: int = 4
    OTP_EXPIRY_SECONDS: int = 60
    
    # Voice Auth Service (HTTP fallback)
    VOICE_AUTH_SERVICE_URL: str = "http://localhost:8001"
    
    # Face Auth Service (HTTP fallback)
    FACE_AUTH_SERVICE_URL: str = "http://localhost:8002"
    
    # RabbitMQ Configuration
    RABBITMQ_HOST: str = "localhost"
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = "guest"
    RABBITMQ_PASSWORD: str = "guest"
    RABBITMQ_VHOST: str = "/"
    
    # Queue Names
    QUEUE_VOICE_EXTRACT: str = "voice.extract"
    QUEUE_VOICE_VERIFY: str = "voice.verify"
    QUEUE_VOICE_RESULT: str = "voice.result"
    QUEUE_FACE_EXTRACT: str = "face.extract"
    QUEUE_FACE_VERIFY: str = "face.verify"
    QUEUE_FACE_RESULT: str = "face.result"
    
    # Exchange Configuration
    EXCHANGE_BIOMETRIC: str = "biometric.direct"
    
    # Verification Thresholds
    VOICE_VERIFY_THRESHOLD: float = 0.8  # Standard
    VOICE_VERIFY_THRESHOLD_OTP: float = 0.85  # Relaxed for OTP
    FACE_VERIFY_TOLERANCE: float = 0.6
    
    # Banking Defaults
    DEFAULT_BALANCE: float = 10000.0
    
    # Session Configuration
    SESSION_CACHE_TTL: int = 86400  # 24 hours in seconds
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()
