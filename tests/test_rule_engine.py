"""Unit tests for the forward-chaining Production Rule Inference Engine."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from database.db import connect_sqlite, init_db
from database.seed import seed_database
from engine.facts import build_working_memory, compute_bmi, validate_profile_input
from engine.rule_engine import InferenceEngine, evaluate_condition


@pytest.fixture()
def engine(tmp_path: Path) -> InferenceEngine:
    db_file = tmp_path / "test_rules.db"
    conn = connect_sqlite(db_file)
    init_db(conn)
    seed_database(conn, create_demo_user=False)
    yield InferenceEngine(conn)
    conn.close()


def _base_profile(**overrides):
    profile = {
        "age": 26,
        "gender": "Prefer not to say",
        "weight_kg": 72.0,
        "height_cm": 175.0,
        "fitness_goal": "Weight Loss",
        "experience_level": "Beginner",
        "available_time_min": 30,
        "workout_location": "Home",
        "equipment": ["None"],
        "limitations": ["None"],
        "preferences": [],
        "days_per_week": 4,
    }
    profile.update(overrides)
    return profile


def test_required_tables_and_seed_counts(engine: InferenceEngine):
    tables = {
        row["name"]
        for row in engine.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    required = {
        "Users",
        "Fitness_Profile",
        "Workout_Exercises",
        "Production_Rules",
        "Workout_Recommendations",
        "Workout_Progress",
    }
    assert required.issubset(tables)

    rules = engine.load_rules(active_only=True)
    assert len(rules) >= 20, f"Expected >= 20 rules, got {len(rules)}"

    exercises = engine.load_exercises()
    categories = {e["category"] for e in exercises}
    assert categories == {
        "Cardio",
        "Strength Training",
        "Yoga",
        "Weight Loss",
        "Muscle Building",
        "Flexibility",
    }
    assert len(exercises) >= 35


def test_bmi_and_validation():
    bmi, cat = compute_bmi(75, 175)
    assert bmi == 24.5
    assert cat == "Normal"

    _, errs = validate_profile_input(_base_profile(age=8, weight_kg=500, height_cm=50))
    assert len(errs) == 3

    cleaned, errs2 = validate_profile_input(
        _base_profile(equipment=["None", "Dumbbells"], limitations=["None", "Knee Pain"])
    )
    assert not errs2
    assert cleaned["equipment"] == ["Dumbbells"]
    assert cleaned["limitations"] == ["Knee Pain"]


def test_condition_ast_operators():
    facts = build_working_memory(_base_profile(age=58, equipment=["Dumbbells"], available_time_min=18))
    assert evaluate_condition({"all": [{"fact": "age", "op": "gte", "value": 55}, {"fact": "available_time_min", "op": "lte", "value": 20}]}, facts)
    assert evaluate_condition({"any": [{"fact": "equipment", "op": "contains", "value": "Dumbbells"}, {"fact": "age", "op": "lt", "value": 18}]}, facts)
    assert evaluate_condition({"not": {"fact": "has_limitations", "op": "is_true", "value": True}}, facts)
    assert not evaluate_condition({"fact": "equipment", "op": "not_contains", "value": "Dumbbells"}, facts)


def test_rule_01_beginner_weight_loss_and_rule_04_bodyweight_home(engine: InferenceEngine):
    res = engine.recommend(_base_profile(available_time_min=45))
    codes = {r["rule_code"] for r in res["matched_rules"]}
    assert "R01" in codes
    assert "R04" in codes
    assert not res["fallback_used"]
    names = {e["name"] for e in res["exercises"]}
    assert "Brisk Walking" in names
    assert "Jumping Jacks" in names
    # R04 guarantees strictly bodyweight zero-equipment home exercises
    for ex in res["exercises"]:
        assert ex["equipment_required"] == ["None"]
        assert ex["location"] in ("Home", "Both")


def test_rule_02_beginner_muscle_gain(engine: InferenceEngine):
    res = engine.recommend(_base_profile(fitness_goal="Muscle Gain", experience_level="Beginner", available_time_min=40))
    codes = {r["rule_code"] for r in res["matched_rules"]}
    assert "R02" in codes
    names = {e["name"] for e in res["exercises"]}
    assert "Push-Ups" in names
    assert "Bodyweight Squats" in names
    assert "Reverse Lunges" in names


def test_rule_03_flexibility_goal(engine: InferenceEngine):
    res = engine.recommend(
        _base_profile(fitness_goal="Flexibility", equipment=["Yoga Mat"], available_time_min=40)
    )
    codes = {r["rule_code"] for r in res["matched_rules"]}
    assert "R03" in codes
    cats = {e["category"] for e in res["exercises"]}
    assert cats & {"Yoga", "Flexibility"}


def test_rule_05_advanced_endurance(engine: InferenceEngine):
    res = engine.recommend(
        _base_profile(
            fitness_goal="Endurance",
            experience_level="Advanced",
            workout_location="Gym",
            equipment=["Kettlebell", "Jump Rope", "Gym Machines"],
            available_time_min=55,
        )
    )
    codes = {r["rule_code"] for r in res["matched_rules"]}
    assert "R05" in codes
    assert "R26" in codes
    names = {e["name"] for e in res["exercises"]}
    assert "HIIT Interval Sprints" in names
    assert len(res["exercises"]) >= 5


def test_rule_06_express_time_cap(engine: InferenceEngine):
    res = engine.recommend(
        _base_profile(
            fitness_goal="Muscle Gain",
            experience_level="Intermediate",
            equipment=["Dumbbells"],
            available_time_min=18,
        )
    )
    codes = {r["rule_code"] for r in res["matched_rules"]}
    assert "R06" in codes
    assert "R09" in codes
    assert res["estimated_duration_min"] <= 18
    assert len(res["exercises"]) <= 4


def test_safety_conflict_resolution_knee_pain(engine: InferenceEngine):
    res = engine.recommend(
        _base_profile(
            fitness_goal="Weight Loss",
            experience_level="Beginner",
            limitations=["Knee Pain"],
            available_time_min=35,
        )
    )
    codes = {r["rule_code"] for r in res["matched_rules"]}
    assert "R20" in codes
    assert "R01" in codes
    names = {e["name"] for e in res["exercises"]}
    assert "Jumping Jacks" not in names
    assert "Beginner Jogging" not in names
    assert "Reverse Lunges" not in names
    for ex in res["exercises"]:
        assert ex["is_low_impact"] is True
        assert "Knee Pain" not in ex["contraindications"]
    assert any(c["winner"] == "R20" and "R01" in c["overridden"] for c in res["conflict_resolution"])


def test_safety_conflict_resolution_back_shoulder_cardio_wrist(engine: InferenceEngine):
    # Back pain overrides heavy deadlift / barbell squat
    back_res = engine.recommend(
        _base_profile(
            fitness_goal="Muscle Gain",
            experience_level="Advanced",
            workout_location="Gym",
            equipment=["Barbell", "Dumbbells", "Pull-up Bar"],
            limitations=["Back Pain"],
            available_time_min=45,
        )
    )
    assert "R21" in {r["rule_code"] for r in back_res["matched_rules"]}
    back_names = {e["name"] for e in back_res["exercises"]}
    assert "Barbell Deadlift" not in back_names
    assert "Barbell Back Squat" not in back_names

    # High blood pressure caps intensity to Moderate & removes HIIT
    bp_res = engine.recommend(
        _base_profile(
            fitness_goal="Endurance",
            experience_level="Advanced",
            limitations=["High Blood Pressure"],
            available_time_min=40,
        )
    )
    assert bp_res["intensity_cap"] == "Moderate"
    assert "HIIT Interval Sprints" not in {e["name"] for e in bp_res["exercises"]}

    # Shoulder injury removes push-ups & overhead press
    sh_res = engine.recommend(
        _base_profile(
            fitness_goal="Muscle Gain",
            experience_level="Intermediate",
            equipment=["Dumbbells"],
            limitations=["Shoulder Injury"],
            available_time_min=35,
        )
    )
    sh_names = {e["name"] for e in sh_res["exercises"]}
    assert "Push-Ups" not in sh_names
    assert "Dumbbell Overhead Press" not in sh_names

    # Wrist pain removes plank & push-ups
    wr_res = engine.recommend(
        _base_profile(
            fitness_goal="Muscle Gain",
            experience_level="Beginner",
            limitations=["Wrist Pain"],
            available_time_min=30,
        )
    )
    wr_names = {e["name"] for e in wr_res["exercises"]}
    assert "Push-Ups" not in wr_names
    assert "Plank Hold" not in wr_names


def test_biometric_bmi_and_senior_rules(engine: InferenceEngine):
    obese_res = engine.recommend(_base_profile(weight_kg=105, height_cm=170, fitness_goal="Weight Loss"))
    assert obese_res["derived_facts"]["bmi"] >= 30.0
    assert "R17" in {r["rule_code"] for r in obese_res["matched_rules"]}
    assert "Jumping Jacks" not in {e["name"] for e in obese_res["exercises"]}

    lean_res = engine.recommend(_base_profile(weight_kg=49, height_cm=175, fitness_goal="Muscle Gain"))
    assert lean_res["derived_facts"]["bmi"] < 18.5
    assert "R18" in {r["rule_code"] for r in lean_res["matched_rules"]}

    senior_res = engine.recommend(_base_profile(age=62, experience_level="Beginner", fitness_goal="General Fitness"))
    assert "R19" in {r["rule_code"] for r in senior_res["matched_rules"]}
    assert senior_res["intensity_cap"] == "Low-Moderate"


def test_fallback_rule_activates_for_unmapped_goal(engine: InferenceEngine):
    res = engine.recommend(_base_profile(fitness_goal="Posture Rehabilitation", available_time_min=30))
    assert res["fallback_used"] is True
    assert "R99" in {r["rule_code"] for r in res["matched_rules"]}
    assert len(res["exercises"]) >= 3


def test_regeneration_varies_plan_safely(engine: InferenceEngine):
    prof = _base_profile(
        fitness_goal="Weight Loss",
        experience_level="Beginner",
        limitations=["Knee Pain"],
        available_time_min=35,
    )
    plan_a = engine.recommend(prof, variant_seed=0)
    plan_b = engine.recommend(prof, variant_seed=1)
    plan_c = engine.recommend(prof, variant_seed=2)
    seq_a = [e["name"] for e in plan_a["exercises"]]
    seq_b = [e["name"] for e in plan_b["exercises"]]
    seq_c = [e["name"] for e in plan_c["exercises"]]
    assert seq_a != seq_b or seq_b != seq_c
    # Safety constraint must hold across ALL regenerated variants
    for p in (plan_a, plan_b, plan_c):
        for ex in p["exercises"]:
            assert ex["is_low_impact"] is True
            assert "Knee Pain" not in ex["contraindications"]
