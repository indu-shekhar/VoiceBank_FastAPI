"""
Face Authentication Service — Configuration
"""
from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    SERVICE_NAME: str = "face-auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8002
    DEBUG: bool = False

    EMBEDDING_VERSION: str = "v1.0.0-dlib-resnet"
    EMBEDDING_DIMENSION: int = 128
    FACE_TOLERANCE: float = 0.6
    TEMP_DIR: str = "/tmp/face-auth"

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()
