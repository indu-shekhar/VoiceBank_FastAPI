"""
Banking Service Routes Package
"""
from app.routes.auth_routes import router as auth_router
from app.routes.banking_routes import router as banking_router

__all__ = ["auth_router", "banking_router"]
