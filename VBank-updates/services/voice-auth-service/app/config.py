"""
Voice Authentication Service Configuration
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Voice Auth Service Settings"""
    
    # Service Configuration
    SERVICE_NAME: str = "voice-auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8001
    DEBUG: bool = False
    
    # Voice Embedding Model
    EMBEDDING_MODEL: str = "speechbrain/spkrec-ecapa-voxceleb"
    EMBEDDING_VERSION: str = "v1.0.0-ecapa-voxceleb"
    EMBEDDING_DIMENSION: int = 192
    
    # Voice Verification Thresholds
    VOICE_VERIFY_THRESHOLD: float = 0.8  # Standard threshold
    VOICE_VERIFY_THRESHOLD_RELAXED: float = 0.85  # Relaxed for OTP scenarios
    
    # Audio Processing
    SAMPLE_RATE: int = 16000
    TEMP_AUDIO_DIR: str = "/tmp/voice-auth"
    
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
    
    # Exchange Configuration
    EXCHANGE_BIOMETRIC: str = "biometric.direct"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()
