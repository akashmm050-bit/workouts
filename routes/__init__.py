"""Flask route blueprints package."""

from .api_routes import api_bp
from .auth_routes import auth_bp
from .page_routes import page_bp

__all__ = ["api_bp", "auth_bp", "page_bp"]
