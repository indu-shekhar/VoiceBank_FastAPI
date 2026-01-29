"""
Voice Authentication Service
"""
from app.config import get_settings

settings = get_settings()

__version__ = "1.0.0"
__service__ = settings.SERVICE_NAME
