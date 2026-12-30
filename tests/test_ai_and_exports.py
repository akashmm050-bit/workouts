"""Tests for Google OAuth flow, AI body/exercise analyzer, and PDF/CSV exports."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import pytest
from authlib.integrations.base_client.sync_app import OAuth2Mixin

from app import create_app
from config import TestConfig
from database.db import ensure_migrations, get_db
from routes.auth_routes import _is_safe_next_url


@pytest.fixture()
def client(tmp_path: Path):
    class TempConfig(TestConfig):
        DATABASE_PATH = tmp_path / "ai_exports.db"

    app = create_app(config_class=TempConfig, seed=True)
    with app.test_client() as test_client:
        yield test_client


@pytest.fixture()
def oauth_client(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        OAuth2Mixin,
        "load_server_metadata",
        lambda _self: {
            "issuer": "https://accounts.google.com",
            "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_endpoint": "https://oauth2.googleapis.com/token",
            "userinfo_endpoint": "https://openidconnect.googleapis.com/v1/userinfo",
            "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
        },
    )

    class OAuthConfig(TestConfig):
        DATABASE_PATH = tmp_path / "oauth.db"
        GOOGLE_CLIENT_ID = "demo-client-id.apps.googleusercontent.com"
        GOOGLE_CLIENT_SECRET = "demo-client-secret"
        GOOGLE_REDIRECT_URI = "http://127.0.0.1:5000/auth/google/callback"

    app = create_app(config_class=OAuthConfig, seed=True)
    with app.test_client() as test_client:
        yield test_client


def _login_demo(client):
    resp = client.post(
        "/login",
        data={"email": "demo@fitrule.ai", "password": "DemoPass123!"},
        follow_redirects=False,
    )
    assert resp.status_code == 302


def test_auth_pages_have_tabs_and_google_button_no_local_preview(client):
    for route in ("/login", "/register"):
        html = client.get(route).data.decode("utf-8")
        assert "Google" in html
        assert "Create Account" in html
        assert "Log In" in html
        assert "Local Google Preview" not in html
        assert "/auth/google" in html


def test_google_oauth_unconfigured_redirects_and_sandbox_removed(client):
    r = client.get("/auth/google?intent=login", follow_redirects=False)
    assert r.status_code == 302
    assert "google_setup=1" in r.headers["Location"]
    setup_page = client.get(r.headers["Location"])
    assert b"Connect Real Google OAuth 2.0" in setup_page.data
    assert b"GOOGLE_CLIENT_SECRET" in setup_page.data

    # Local preview bypass route must not exist
    sb = client.post("/auth/google/sandbox", data={"intent": "login"})
    assert sb.status_code == 404


def test_google_oauth_configured_redirects_to_google(oauth_client):
    r = oauth_client.get("/auth/google?intent=login", follow_redirects=False)
    assert r.status_code == 302
    loc = r.headers["Location"]
    assert "accounts.google.com/o/oauth2/v2/auth" in loc
    assert "demo-client-id.apps.googleusercontent.com" in loc
    assert "state=" in loc
    assert "http%3A%2F%2F127.0.0.1%3A5000%2Fauth%2Fgoogle%2Fcallback" in loc


def test_auth_next_url_rejects_external_targets():
    assert _is_safe_next_url("/dashboard")
    assert not _is_safe_next_url("//example.com")
    assert not _is_safe_next_url("/\\example.com")


class FakeGoogleResponse:
    def __init__(self, profile: dict[str, object]):
        self.profile = profile

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self.profile


def _complete_google_login(client, monkeypatch, profile: dict[str, object]):
    auth_redirect = client.get("/auth/google?intent=login")
    state = parse_qs(urlparse(auth_redirect.headers["Location"]).query)["state"][0]
    google = client.application.extensions["google_oauth"].create_client("google")

    def fetch_access_token(**kwargs):
        assert kwargs["code"] == "test-authorization-code"
        return {"access_token": "test-access-token", "token_type": "Bearer"}

    monkeypatch.setattr(google, "fetch_access_token", fetch_access_token)
    monkeypatch.setattr(google, "get", lambda _path, **_kwargs: FakeGoogleResponse(profile))
    callback_query = urlencode({"code": "test-authorization-code", "state": state})
    return client.get(f"/auth/google/callback?{callback_query}")


def test_google_callback_creates_account_and_logout_clears_session(oauth_client, monkeypatch):
    profile = {
        "sub": "google-user-123",
        "email": "new-google-user@example.com",
        "email_verified": True,
        "name": "Google Athlete",
        "picture": "https://example.com/avatar.png",
    }

    callback = _complete_google_login(oauth_client, monkeypatch, profile)
    assert callback.status_code == 302
    assert "/profile" in callback.headers["Location"]

    with oauth_client.application.app_context():
        user = get_db().execute(
            "SELECT id, full_name, email, auth_provider, google_sub, avatar_url FROM Users WHERE email = ?",
            ("new-google-user@example.com",),
        ).fetchone()
        assert user is not None
        assert user["full_name"] == "Google Athlete"
        assert user["auth_provider"] == "google"
        assert user["google_sub"] == "google-user-123"
        assert user["avatar_url"] == "https://example.com/avatar.png"

    with oauth_client.session_transaction() as session:
        assert session["user_id"] == user["id"]
    assert oauth_client.get("/profile").status_code == 200

    logout = oauth_client.get("/logout")
    assert logout.status_code == 302
    assert oauth_client.get("/profile").status_code == 302
    with oauth_client.session_transaction() as session:
        assert "user_id" not in session


def test_google_callback_links_verified_email_without_changing_password(oauth_client, monkeypatch):
    registration = oauth_client.post(
        "/register",
        data={
            "full_name": "Local Athlete",
            "email": "link@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert registration.status_code == 302
    oauth_client.get("/logout")

    with oauth_client.application.app_context():
        existing = get_db().execute(
            "SELECT id, password_hash FROM Users WHERE email = ?", ("link@example.com",)
        ).fetchone()
        existing_id = existing["id"]
        password_hash = existing["password_hash"]

    profile = {
        "sub": "google-link-456",
        "email": "LINK@example.com",
        "email_verified": True,
        "name": "Google Name",
        "picture": "https://example.com/link-avatar.png",
    }
    callback = _complete_google_login(oauth_client, monkeypatch, profile)
    assert callback.status_code == 302
    assert "/dashboard" in callback.headers["Location"]

    with oauth_client.application.app_context():
        linked = get_db().execute(
            "SELECT id, password_hash, google_sub, avatar_url FROM Users WHERE email = ?",
            ("link@example.com",),
        ).fetchone()
        assert linked["id"] == existing_id
        assert linked["password_hash"] == password_hash
        assert linked["google_sub"] == "google-link-456"
        assert linked["avatar_url"] == "https://example.com/link-avatar.png"

    oauth_client.get("/logout")
    local_login = oauth_client.post(
        "/login",
        data={"email": "link@example.com", "password": "StrongPassword123"},
    )
    assert local_login.status_code == 302
    assert "/dashboard" in local_login.headers["Location"]


def test_google_callback_rejects_invalid_state_and_unverified_email(oauth_client, monkeypatch):
    auth_redirect = oauth_client.get("/auth/google")
    assert auth_redirect.status_code == 302
    query = urlencode({"code": "test-authorization-code", "state": "not-the-issued-state"})
    invalid_state = oauth_client.get(f"/auth/google/callback?{query}")
    assert invalid_state.status_code == 302
    assert "/login" in invalid_state.headers["Location"]

    cancelled = oauth_client.get("/auth/google/callback?error=access_denied")
    assert cancelled.status_code == 302
    assert b"Google sign-in could not be completed" in oauth_client.get("/login").data

    profile = {
        "sub": "google-unverified-789",
        "email": "unverified@example.com",
        "email_verified": False,
        "name": "Unverified User",
    }
    unverified = _complete_google_login(oauth_client, monkeypatch, profile)
    assert unverified.status_code == 302
    with oauth_client.application.app_context():
        user = get_db().execute(
            "SELECT id FROM Users WHERE email = ?", ("unverified@example.com",)
        ).fetchone()
        assert user is None

    assert oauth_client.application.config["SESSION_COOKIE_HTTPONLY"] is True
    assert oauth_client.application.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_google_invalid_client_error_shows_actionable_message(oauth_client):
    callback = oauth_client.get("/auth/google/callback?error=invalid_client")
    assert callback.status_code == 302
    login_page = oauth_client.get("/login")
    assert b"Client ID and Client Secret belong to the same Web application client" in login_page.data


def test_google_callback_does_not_replace_a_different_google_link(oauth_client, monkeypatch):
    existing_profile = {
        "sub": "google-original-123",
        "email": "shared@example.com",
        "email_verified": True,
        "name": "Original Google User",
    }
    first_login = _complete_google_login(oauth_client, monkeypatch, existing_profile)
    assert first_login.status_code == 302
    oauth_client.get("/logout")

    conflicting_profile = {
        "sub": "google-other-456",
        "email": "shared@example.com",
        "email_verified": True,
        "name": "Other Google User",
    }
    conflict = _complete_google_login(oauth_client, monkeypatch, conflicting_profile)
    assert conflict.status_code == 302
    assert "/login" in conflict.headers["Location"]
    assert b"already linked to a different Google account" in oauth_client.get("/login").data

    with oauth_client.application.app_context():
        user = get_db().execute(
            "SELECT google_sub FROM Users WHERE email = ?", ("shared@example.com",)
        ).fetchone()
        assert user["google_sub"] == "google-original-123"


def test_ai_auto_build_body_plan_and_save_simulation(client):
    _login_demo(client)
    res = client.post("/api/recommendations/auto-build", json={"body_focus": "Upper Body"})
    assert res.status_code == 200
    rec = res.get_json()["recommendation"]
    assert "Upper Body" in rec["plan_title"]
    ai = rec["ai_analysis"]
    assert ai["bmr_kcal"] > 800
    assert ai["tdee_kcal"] > ai["bmr_kcal"]
    assert "bpm" in ai["target_hr_zone"]
    assert ai["hydration_liters"] >= 1.8

    # Save live simulation into account
    sim_save = client.post(
        "/api/recommendations/save-simulation",
        json={
            "age": 30,
            "weight_kg": 75,
            "height_cm": 175,
            "fitness_goal": "Weight Loss",
            "experience_level": "Beginner",
            "available_time_min": 20,
            "workout_location": "Home",
            "body_focus": "Core & Stability",
            "equipment": ["None"],
            "limitations": ["Knee Pain"],
            "preferences": ["Low Impact"],
            "days_per_week": 4,
        },
    )
    assert sim_save.status_code == 200
    saved_rec = sim_save.get_json()["recommendation"]
    assert saved_rec["estimated_duration_min"] <= 20
    assert saved_rec["ai_analysis"]["bmi"] == 24.5


def test_exercise_library_ai_single_and_batch_analysis(client):
    # Find Jumping Jacks id
    all_ex = client.get("/api/exercises").get_json()["exercises"]
    jj = next(e for e in all_ex if e["name"] == "Jumping Jacks")

    # Guest/override with Knee Pain must flag Jumping Jacks as Avoid — Safety Conflict
    r = client.post(
        f"/api/exercises/{jj['id']}/analyze",
        json={
            "weight_kg": 88,
            "height_cm": 172,
            "fitness_goal": "Weight Loss",
            "experience_level": "Beginner",
            "workout_location": "Home",
            "limitations": ["Knee Pain"],
        },
    )
    assert r.status_code == 200
    data = r.get_json()
    assert data["verdict_tone"] == "red"
    assert "Avoid" in data["verdict"]
    assert any(b["rule_code"] == "R20" for b in data["blocking_rules"])
    assert len(data["alternatives"]) >= 1

    # Batch analysis for Yoga
    b = client.post("/api/exercises/analyze-batch", json={"category": "Yoga"})
    assert b.status_code == 200
    bd = b.get_json()
    assert bd["analyzed_count"] >= 5
    assert len(bd["all_ranked"]) == bd["analyzed_count"]


def test_all_pdf_and_csv_exports(client):
    # Public exports
    for path in (
        "/api/export/rules.pdf",
        "/api/export/rules.csv",
        "/api/export/exercises.pdf?category=Yoga",
        "/api/export/exercises.csv?category=Yoga",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
        if path.endswith(".pdf") or ".pdf?" in path:
            assert resp.data.startswith(b"%PDF-"), path
            assert "application/pdf" in resp.content_type
        else:
            assert resp.data.startswith(b"\xef\xbb\xbf"), path
            assert "text/csv" in resp.content_type

    # Simulation POST exports
    sim_payload = {
        "age": 34,
        "weight_kg": 80,
        "height_cm": 172,
        "fitness_goal": "Weight Loss",
        "experience_level": "Beginner",
        "available_time_min": 25,
        "workout_location": "Home",
        "equipment": ["None"],
        "limitations": ["Knee Pain"],
        "preferences": [],
        "days_per_week": 4,
        "body_focus": "Auto",
    }
    sim_pdf = client.post("/api/export/simulation.pdf", json=sim_payload)
    assert sim_pdf.status_code == 200
    assert sim_pdf.data.startswith(b"%PDF-")

    sim_csv = client.post("/api/export/simulation.csv", json=sim_payload)
    assert sim_csv.status_code == 200
    assert sim_csv.data.startswith(b"\xef\xbb\xbf")

    # Authenticated exports
    _login_demo(client)
    for path in (
        "/api/export/plan.pdf",
        "/api/export/plan.csv",
        "/api/export/schedule.pdf",
        "/api/export/schedule.csv",
        "/api/export/progress.pdf",
        "/api/export/progress.csv",
        "/api/export/full-report.pdf",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
        if path.endswith(".pdf"):
            assert resp.data.startswith(b"%PDF-"), path
        else:
            assert resp.data.startswith(b"\xef\xbb\xbf"), path


def test_migration_upgrades_legacy_tables(tmp_path: Path):
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE Users (id INTEGER PRIMARY KEY, full_name TEXT, email TEXT, password_hash TEXT)")
    conn.execute("CREATE TABLE Workout_Recommendations (id INTEGER PRIMARY KEY, user_id INTEGER)")
    ensure_migrations(conn)
    u_cols = {r["name"] for r in conn.execute("PRAGMA table_info(Users)").fetchall()}
    r_cols = {r["name"] for r in conn.execute("PRAGMA table_info(Workout_Recommendations)").fetchall()}
    assert {"auth_provider", "google_sub", "avatar_url"}.issubset(u_cols)
    assert "ai_analysis_json" in r_cols
    conn.close()
