"""Tests for Google OAuth flow, AI body/exercise analyzer, and PDF/CSV exports."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app import create_app
from config import TestConfig
from database.db import ensure_migrations


@pytest.fixture()
def client(tmp_path: Path):
    class TempConfig(TestConfig):
        DATABASE_PATH = tmp_path / "ai_exports.db"

    app = create_app(config_class=TempConfig, seed=True)
    with app.test_client() as test_client:
        yield test_client


@pytest.fixture()
def oauth_client(tmp_path: Path):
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
