"""
Face Authentication Service Configuration
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Face Auth Service Settings"""
    
    # Service Configuration
    SERVICE_NAME: str = "face-auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8002
    DEBUG: bool = False
    
    # Face Embedding Configuration
    EMBEDDING_VERSION: str = "v1.0.0-dlib-resnet"
    EMBEDDING_DIMENSION: int = 128
    
    # Face Verification Settings
    FACE_TOLERANCE: float = 0.6  # Lower = stricter (face_recognition default)
    
    # Temp File Storage
    TEMP_FACE_DIR: str = "/tmp/face-auth"
    
    # RabbitMQ Configuration
    RABBITMQ_HOST: str = "localhost"
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = "guest"
    RABBITMQ_PASSWORD: str = "guest"
    RABBITMQ_VHOST: str = "/"
    
    # Queue Names
    QUEUE_FACE_EXTRACT: str = "face.extract"
    QUEUE_FACE_VERIFY: str = "face.verify"
    QUEUE_FACE_RESULT: str = "face.result"
    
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
