"""Application configuration for the Workout Recommender Expert System."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    key_file = INSTANCE_DIR / ".secret_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_hex(32)
    key_file.write_text(generated, encoding="utf-8")
    return generated


def _load_dotenv_if_present() -> None:
    """Minimal .env loader (no extra dependency) for optional Google OAuth keys."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_load_dotenv_if_present()


class Config:
    """Default application configuration."""

    SECRET_KEY = _load_or_create_secret_key()
    DATABASE_PATH = Path(
        os.environ.get("DATABASE_PATH", str(INSTANCE_DIR / "workout_expert.db"))
    )
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    JSON_SORT_KEYS = False
    TESTING = False

    # Optional Google OAuth 2.0 credentials (set via env or .env file)
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "").strip()


class TestConfig(Config):
    """Configuration for automated test suites."""

    TESTING = True
    SECRET_KEY = "test-secret-key-not-for-production"
    GOOGLE_CLIENT_ID = ""
    GOOGLE_CLIENT_SECRET = ""
