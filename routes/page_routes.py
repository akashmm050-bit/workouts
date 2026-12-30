"""Server-rendered page routes for the Workout Recommender application."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from flask import Blueprint, g, render_template

from database.db import get_db
from engine.ai_analyzer import BODY_FOCUS_OPTIONS, compute_body_analysis
from engine.facts import (
    EQUIPMENT_OPTIONS,
    EXPERIENCE_OPTIONS,
    GENDER_OPTIONS,
    GOAL_OPTIONS,
    LIMITATION_OPTIONS,
    LOCATION_OPTIONS,
    PREFERENCE_OPTIONS,
)
from engine.rule_engine import InferenceEngine
from routes.auth_routes import login_required

page_bp = Blueprint("page", __name__)

CATEGORIES = [
    {
        "name": "Cardio",
        "image": "/static/images/cat-cardio.png",
        "desc": "Aerobic conditioning, steady walking, jogging, cycling & interval stamina.",
        "accent": "emerald",
    },
    {
        "name": "Strength Training",
        "image": "/static/images/cat-strength.png",
        "desc": "Foundational push-ups, squats, lunges, bands, and guided gym machines.",
        "accent": "navy",
    },
    {
        "name": "Yoga",
        "image": "/static/images/cat-yoga.png",
        "desc": "Vinyasa flow, gentle Hatha, breathwork & restorative evening sequences.",
        "accent": "teal",
    },
    {
        "name": "Weight Loss",
        "image": "/static/images/cat-weight-loss.png",
        "desc": "Low-impact fat-burn circuits, HIIT sprints, mountain climbers & Tabata.",
        "accent": "emerald",
    },
    {
        "name": "Muscle Building",
        "image": "/static/images/cat-muscle.png",
        "desc": "Progressive dumbbell & barbell compound lifts engineered for hypertrophy.",
        "accent": "navy",
    },
    {
        "name": "Flexibility",
        "image": "/static/images/cat-flexibility.png",
        "desc": "Dynamic warm-ups, hamstring/hip openers, posture & spine mobility.",
        "accent": "teal",
    },
]


def _get_user_profile(user_id: int) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute(
        "SELECT * FROM Fitness_Profile WHERE user_id = ?", (user_id,)
    ).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "age": row["age"],
        "gender": row["gender"],
        "weight_kg": row["weight_kg"],
        "height_cm": row["height_cm"],
        "bmi": row["bmi"],
        "bmi_category": row["bmi_category"],
        "fitness_goal": row["fitness_goal"],
        "experience_level": row["experience_level"],
        "available_time_min": row["available_time_min"],
        "workout_location": row["workout_location"],
        "equipment": json.loads(row["equipment_json"]),
        "limitations": json.loads(row["limitations_json"]),
        "preferences": json.loads(row["preferences_json"]),
        "days_per_week": row["days_per_week"],
        "updated_at": row["updated_at"],
    }


def _decode_recommendation_row(row: Any) -> dict[str, Any]:
    derived = json.loads(row["derived_facts_json"])
    matched = json.loads(row["matched_rules_json"])
    raw_ai = {}
    if "ai_analysis_json" in row.keys() and row["ai_analysis_json"]:
        try:
            raw_ai = json.loads(row["ai_analysis_json"])
        except json.JSONDecodeError:
            raw_ai = {}
    if not raw_ai:
        raw_ai = compute_body_analysis(
            facts=derived,
            intensity_cap=row["intensity_cap"],
            matched_rules=matched,
        )

    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "generated_at": row["generated_at"],
        "variant_seed": row["variant_seed"],
        "plan_title": row["plan_title"],
        "plan_summary": row["plan_summary"],
        "estimated_duration_min": row["estimated_duration_min"],
        "estimated_calories": row["estimated_calories"],
        "difficulty_level": row["difficulty_level"],
        "intensity_cap": row["intensity_cap"],
        "input_snapshot": json.loads(row["input_snapshot_json"]),
        "derived_facts": derived,
        "matched_rules": matched,
        "conflict_resolution": json.loads(row["conflict_resolution_json"]),
        "exercises": json.loads(row["exercises_json"]),
        "weekly_schedule": json.loads(row["weekly_schedule_json"]),
        "safety_adjustments": json.loads(row["safety_adjustments_json"]),
        "ai_analysis": raw_ai,
        "fallback_used": bool(row["fallback_used"]),
    }


def _get_latest_recommendation(user_id: int) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute(
        """
        SELECT * FROM Workout_Recommendations
        WHERE user_id = ?
        ORDER BY id DESC LIMIT 1
        """,
        (user_id,),
    ).fetchone()
    if not row:
        return None
    return _decode_recommendation_row(row)


def compute_progress_summary(user_id: int, days_per_week: int = 4) -> dict[str, Any]:
    """Compute dashboard KPIs, streak, weekly trend, and category counts."""
    db = get_db()
    rows = db.execute(
        """
        SELECT * FROM Workout_Progress
        WHERE user_id = ?
        ORDER BY workout_date DESC, id DESC
        """,
        (user_id,),
    ).fetchall()
    logs = [dict(r) for r in rows]

    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    week_dates = [(week_start + timedelta(days=i)) for i in range(7)]

    completed_logs = [l for l in logs if l["status"] in ("Completed", "Partial")]
    total_workouts = len(completed_logs)
    total_minutes = sum(int(l["duration_min"]) for l in completed_logs)
    total_calories = sum(int(l["calories_burned"]) for l in completed_logs)

    completed_date_set = {l["workout_date"] for l in completed_logs}
    streak = 0
    cursor_date = today if today.isoformat() in completed_date_set else today - timedelta(days=1)
    while cursor_date.isoformat() in completed_date_set:
        streak += 1
        cursor_date -= timedelta(days=1)

    this_week_completed_dates = {
        l["workout_date"]
        for l in completed_logs
        if week_start.isoformat() <= l["workout_date"] <= (week_start + timedelta(days=6)).isoformat()
    }
    weekly_sessions_done = len(this_week_completed_dates)
    weekly_adherence_pct = min(100, round((weekly_sessions_done / max(1, days_per_week)) * 100))

    minutes_by_date: dict[str, int] = {}
    for l in completed_logs:
        minutes_by_date[l["workout_date"]] = minutes_by_date.get(l["workout_date"], 0) + int(l["duration_min"])
    weekly_bars = [
        {
            "short_day": d.strftime("%a"),
            "date": d.isoformat(),
            "minutes": minutes_by_date.get(d.isoformat(), 0),
            "is_today": d == today,
        }
        for d in week_dates
    ]

    category_counts: dict[str, int] = {}
    for l in completed_logs:
        cat = l["category"]
        category_counts[cat] = category_counts.get(cat, 0) + 1

    return {
        "logs": logs,
        "recent_logs": logs[:6],
        "total_workouts": total_workouts,
        "total_minutes": total_minutes,
        "total_calories": total_calories,
        "streak_days": streak,
        "weekly_sessions_done": weekly_sessions_done,
        "weekly_goal": days_per_week,
        "weekly_adherence_pct": weekly_adherence_pct,
        "weekly_bars": weekly_bars,
        "category_counts": category_counts,
        "completed_dates_this_week": list(this_week_completed_dates),
    }


@page_bp.route("/")
def home() -> str:
    db = get_db()
    rule_count = db.execute(
        "SELECT COUNT(*) AS c FROM Production_Rules WHERE is_active = 1"
    ).fetchone()["c"]
    exercise_count = db.execute(
        "SELECT COUNT(*) AS c FROM Workout_Exercises"
    ).fetchone()["c"]
    sample_rules = db.execute(
        """
        SELECT rule_code, name, category, priority, rule_type, condition_text, action_text
        FROM Production_Rules
        WHERE rule_code IN ('R01', 'R02', 'R03', 'R04', 'R05', 'R06', 'R20')
        ORDER BY rule_code ASC
        """
    ).fetchall()
    return render_template(
        "index.html",
        categories=CATEGORIES,
        rule_count=rule_count,
        exercise_count=exercise_count,
        sample_rules=[dict(r) for r in sample_rules],
    )


@page_bp.route("/dashboard")
@login_required
def dashboard() -> Any:
    profile = _get_user_profile(g.user["id"])
    latest_rec = _get_latest_recommendation(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    stats = compute_progress_summary(g.user["id"], days_per_week=days_goal)
    today_name = date.today().strftime("%A")
    today_plan = None
    if latest_rec and latest_rec["weekly_schedule"]:
        today_plan = next(
            (d for d in latest_rec["weekly_schedule"] if d["day"] == today_name),
            latest_rec["weekly_schedule"][0],
        )
    return render_template(
        "dashboard.html",
        profile=profile,
        latest_rec=latest_rec,
        stats=stats,
        today_name=today_name,
        today_plan=today_plan,
        today_iso=date.today().isoformat(),
    )


@page_bp.route("/profile")
@login_required
def profile() -> Any:
    user_profile = _get_user_profile(g.user["id"])
    return render_template(
        "profile.html",
        profile=user_profile,
        goal_options=GOAL_OPTIONS,
        experience_options=EXPERIENCE_OPTIONS,
        location_options=LOCATION_OPTIONS,
        gender_options=GENDER_OPTIONS,
        equipment_options=EQUIPMENT_OPTIONS,
        limitation_options=LIMITATION_OPTIONS,
        preference_options=PREFERENCE_OPTIONS,
    )


@page_bp.route("/recommendations")
@login_required
def recommendations() -> Any:
    profile = _get_user_profile(g.user["id"])
    latest_rec = _get_latest_recommendation(g.user["id"])
    history_rows = get_db().execute(
        """
        SELECT id, session_id, generated_at, variant_seed, plan_title,
               estimated_duration_min, estimated_calories, difficulty_level, fallback_used
        FROM Workout_Recommendations
        WHERE user_id = ?
        ORDER BY id DESC LIMIT 8
        """,
        (g.user["id"],),
    ).fetchall()
    return render_template(
        "recommendations.html",
        profile=profile,
        latest_rec=latest_rec,
        body_focus_options=BODY_FOCUS_OPTIONS,
        history=[dict(r) for r in history_rows],
        today_iso=date.today().isoformat(),
    )


@page_bp.route("/exercises")
def exercises() -> str:
    engine = InferenceEngine(get_db())
    all_exercises = engine.load_exercises()
    user_profile = _get_user_profile(g.user["id"]) if g.user else None
    return render_template(
        "exercises.html",
        exercises=all_exercises,
        categories=[c["name"] for c in CATEGORIES],
        profile=user_profile,
        goal_options=GOAL_OPTIONS,
        experience_options=EXPERIENCE_OPTIONS,
        location_options=LOCATION_OPTIONS,
        limitation_options=LIMITATION_OPTIONS,
    )


@page_bp.route("/schedule")
@login_required
def schedule() -> Any:
    profile = _get_user_profile(g.user["id"])
    latest_rec = _get_latest_recommendation(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    stats = compute_progress_summary(g.user["id"], days_per_week=days_goal)
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    week_dates_map = {
        (week_start + timedelta(days=i)).strftime("%A"): (week_start + timedelta(days=i)).isoformat()
        for i in range(7)
    }
    completed_set = set(stats["completed_dates_this_week"])
    return render_template(
        "schedule.html",
        profile=profile,
        latest_rec=latest_rec,
        week_dates_map=week_dates_map,
        completed_set=completed_set,
        today_name=today.strftime("%A"),
    )


@page_bp.route("/rules")
def rules() -> str:
    engine = InferenceEngine(get_db())
    all_rules = engine.load_rules(active_only=False)
    rule_categories = sorted({r["category"] for r in all_rules})
    user_profile = _get_user_profile(g.user["id"]) if g.user else None
    return render_template(
        "rules.html",
        rules=all_rules,
        rule_categories=rule_categories,
        profile=user_profile,
        body_focus_options=BODY_FOCUS_OPTIONS,
        goal_options=GOAL_OPTIONS,
        experience_options=EXPERIENCE_OPTIONS,
        location_options=LOCATION_OPTIONS,
        gender_options=GENDER_OPTIONS,
        equipment_options=EQUIPMENT_OPTIONS,
        limitation_options=LIMITATION_OPTIONS,
        preference_options=PREFERENCE_OPTIONS,
    )


@page_bp.route("/progress")
@login_required
def progress() -> Any:
    profile = _get_user_profile(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    stats = compute_progress_summary(g.user["id"], days_per_week=days_goal)
    exercises_list = get_db().execute(
        "SELECT id, name, category, duration_min, calories_per_session, difficulty FROM Workout_Exercises ORDER BY name"
    ).fetchall()
    return render_template(
        "progress.html",
        profile=profile,
        stats=stats,
        exercises=[dict(e) for e in exercises_list],
        categories=[c["name"] for c in CATEGORIES],
        today_iso=date.today().isoformat(),
    )


@page_bp.route("/docs")
def docs() -> str:
    engine = InferenceEngine(get_db())
    all_rules = engine.load_rules(active_only=True)
    db = get_db()
    counts = {
        "users": db.execute("SELECT COUNT(*) AS c FROM Users").fetchone()["c"],
        "exercises": db.execute("SELECT COUNT(*) AS c FROM Workout_Exercises").fetchone()["c"],
        "rules": len(all_rules),
    }
    return render_template("docs.html", rules=all_rules, counts=counts)
