"""
Voice Authentication Service — Configuration
"""
from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    SERVICE_NAME: str = "voice-auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8001
    DEBUG: bool = False

    # Embedding model
    EMBEDDING_MODEL: str = "speechbrain/spkrec-ecapa-voxceleb"
    EMBEDDING_VERSION: str = "v1.0.0-ecapa-voxceleb"
    EMBEDDING_DIMENSION: int = 192
    MODEL_CACHE_DIR: str = "/tmp/speechbrain_models/spkrec-ecapa-voxceleb"

    # Defaults
    VOICE_VERIFY_THRESHOLD: float = 0.75
    SAMPLE_RATE: int = 16000
    TEMP_DIR: str = "/tmp/voice-auth"

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()
