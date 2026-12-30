"""Integration tests for Flask routes, authentication, API validation, and persistence."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from app import create_app
from config import TestConfig


@pytest.fixture()
def client(tmp_path: Path):
    class TempTestConfig(TestConfig):
        DATABASE_PATH = tmp_path / "integration.db"

    app = create_app(config_class=TempTestConfig, seed=True)
    with app.test_client() as test_client:
        yield test_client


def test_public_pages_and_health(client):
    for url in ["/", "/exercises", "/rules", "/docs", "/login", "/register"]:
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}"

    health = client.get("/api/health").get_json()
    assert health["status"] == "ok"
    assert health["active_rules"] >= 20
    assert health["exercises"] >= 35


def test_protected_routes_require_login(client):
    for page in ["/dashboard", "/profile", "/recommendations", "/schedule", "/progress"]:
        resp = client.get(page, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    api_resp = client.get("/api/profile")
    assert api_resp.status_code == 401


def test_register_profile_recommend_regenerate_progress_lifecycle(client):
    # Register new user
    reg = client.post(
        "/register",
        data={
            "full_name": "Test Athlete",
            "email": "athlete@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
        follow_redirects=False,
    )
    assert reg.status_code == 302
    assert "/profile" in reg.headers["Location"]

    # Duplicate registration fails gracefully
    client.get("/logout")
    dup = client.post(
        "/register",
        data={
            "full_name": "Dup User",
            "email": "athlete@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert b"already exists" in dup.data

    # Log back in
    login = client.post(
        "/login",
        data={"email": "athlete@example.com", "password": "StrongPassword123"},
        follow_redirects=False,
    )
    assert login.status_code == 302

    # Invalid profile rejected with 400
    bad = client.put("/api/profile", json={"age": 9, "weight_kg": 70, "height_cm": 170})
    assert bad.status_code == 400

    # Valid profile saved + auto-generates recommendation
    save = client.put(
        "/api/profile",
        json={
            "age": 31,
            "gender": "Female",
            "weight_kg": 68,
            "height_cm": 165,
            "fitness_goal": "Weight Loss",
            "experience_level": "Beginner",
            "available_time_min": 20,
            "workout_location": "Home",
            "equipment": ["None"],
            "limitations": ["Knee Pain"],
            "preferences": ["Low Impact"],
            "days_per_week": 4,
        },
    )
    assert save.status_code == 200
    rec = save.get_json()["recommendation"]
    assert rec["estimated_duration_min"] <= 20
    rule_codes = {r["rule_code"] for r in rec["matched_rules"]}
    assert {"R01", "R04", "R06", "R20"}.issubset(rule_codes)

    # Regenerate increments variant_seed
    regen = client.post("/api/recommendations/regenerate")
    assert regen.status_code == 200
    assert regen.get_json()["variant_seed"] == 1

    # All authenticated pages render 200
    for url in ["/dashboard", "/profile", "/recommendations", "/schedule", "/progress"]:
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}"

    # Complete schedule day & log custom progress
    sched_resp = client.post(
        "/api/schedule/complete-day",
        json={"day": "Monday", "workout_date": date.today().isoformat()},
    )
    assert sched_resp.status_code == 200

    log_resp = client.post(
        "/api/progress",
        json={
            "exercise_name": "Brisk Walking",
            "category": "Cardio",
            "workout_date": date.today().isoformat(),
            "duration_min": 20,
            "calories_burned": 120,
            "difficulty_completed": "Beginner",
            "status": "Completed",
            "notes": "Morning test walk",
        },
    )
    assert log_resp.status_code == 201
    log_id = log_resp.get_json()["id"]

    # Delete log works
    del_resp = client.delete(f"/api/progress/{log_id}")
    assert del_resp.status_code == 200
    # Deleting again returns 404
    assert client.delete(f"/api/progress/{log_id}").status_code == 404


def test_simulator_and_error_handlers(client):
    sim = client.post(
        "/api/rules/simulate",
        json={
            "age": 30,
            "weight_kg": 70,
            "height_cm": 170,
            "fitness_goal": "Custom Mobility Goal",
            "experience_level": "Beginner",
            "available_time_min": 25,
            "workout_location": "Home",
            "equipment": ["None"],
            "limitations": ["None"],
            "preferences": [],
            "allow_custom_goal": True,
        },
    )
    assert sim.status_code == 200
    assert sim.get_json()["fallback_used"] is True

    # Filter endpoints
    ex_resp = client.get("/api/exercises?category=Yoga")
    assert ex_resp.status_code == 200
    assert ex_resp.get_json()["count"] >= 5

    # 404 HTML and API JSON
    assert client.get("/nonexistent-route").status_code == 404
    api_404 = client.get("/api/does-not-exist")
    assert api_404.status_code == 404
    assert "error" in api_404.get_json()
