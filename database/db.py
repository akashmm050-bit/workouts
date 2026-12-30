"""SQLite connection helpers, schema initialization, and safe migrations."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from flask import Flask, current_app, g

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect_sqlite(db_path: Path | str) -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys and Row factory."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def get_db() -> sqlite3.Connection:
    """Return a request-scoped SQLite connection."""
    if "db" not in g:
        g.db = connect_sqlite(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    """Close the request-scoped SQLite connection if present."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _column_names(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {r["name"] for r in rows}


def ensure_migrations(conn: sqlite3.Connection) -> None:
    """Idempotently add newly introduced columns to existing databases."""
    user_cols = _column_names(conn, "Users")
    if "auth_provider" not in user_cols:
        conn.execute("ALTER TABLE Users ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'local'")
    if "google_sub" not in user_cols:
        conn.execute("ALTER TABLE Users ADD COLUMN google_sub TEXT")
    if "avatar_url" not in user_cols:
        conn.execute("ALTER TABLE Users ADD COLUMN avatar_url TEXT DEFAULT ''")

    rec_cols = _column_names(conn, "Workout_Recommendations")
    if "ai_analysis_json" not in rec_cols:
        conn.execute("ALTER TABLE Workout_Recommendations ADD COLUMN ai_analysis_json TEXT NOT NULL DEFAULT '{}'")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_users_google_sub ON Users (google_sub)")
    conn.commit()


def init_db(conn: sqlite3.Connection) -> None:
    """Execute schema.sql and apply any forward migrations."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    ensure_migrations(conn)
    conn.commit()


def init_app_db(app: Flask, seed: bool = True) -> None:
    """Register teardown handler and ensure schema (and optional seed) exist."""
    app.teardown_appcontext(close_db)
    db_path = Path(app.config["DATABASE_PATH"])
    conn = connect_sqlite(db_path)
    try:
        init_db(conn)
        if seed:
            from .seed import seed_database

            seed_database(conn)
    finally:
        conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert sqlite3.Row list into plain dictionaries."""
    return [dict(row) for row in rows]
