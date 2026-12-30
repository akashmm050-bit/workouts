"""REST API endpoints: profile, AI analysis, rule engine, exercises, progress, and PDF/CSV exports."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from flask import Blueprint, Response, g, jsonify, request

from database.db import get_db
from engine.ai_analyzer import (
    analyze_and_build_plan,
    analyze_exercise_batch,
    analyze_single_exercise,
)
from engine.facts import build_working_memory, validate_profile_input
from engine.reports import (
    exercises_csv_bytes,
    exercises_pdf_bytes,
    full_report_pdf_bytes,
    plan_csv_bytes,
    plan_pdf_bytes,
    progress_csv_bytes,
    progress_pdf_bytes,
    rules_csv_bytes,
    rules_pdf_bytes,
    schedule_csv_bytes,
    schedule_pdf_bytes,
)
from engine.rule_engine import InferenceEngine
from routes.auth_routes import login_required
from routes.page_routes import (
    _decode_recommendation_row,
    _get_latest_recommendation,
    _get_user_profile,
    compute_progress_summary,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _persist_recommendation(user_id: int, result: dict[str, Any]) -> dict[str, Any]:
    db = get_db()
    cur = db.execute(
        """
        INSERT INTO Workout_Recommendations (
            user_id, session_id, variant_seed, plan_title, plan_summary,
            estimated_duration_min, estimated_calories, difficulty_level,
            intensity_cap, input_snapshot_json, derived_facts_json,
            matched_rules_json, conflict_resolution_json, exercises_json,
            weekly_schedule_json, safety_adjustments_json, ai_analysis_json,
            fallback_used
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            result["session_id"],
            result["variant_seed"],
            result["plan_title"],
            result["plan_summary"],
            result["estimated_duration_min"],
            result["estimated_calories"],
            result["difficulty_level"],
            result["intensity_cap"],
            json.dumps(result["input_snapshot"]),
            json.dumps(result["derived_facts"]),
            json.dumps(result["matched_rules"]),
            json.dumps(result["conflict_resolution"]),
            json.dumps(result["exercises"]),
            json.dumps(result["weekly_schedule"]),
            json.dumps(result["safety_adjustments"]),
            json.dumps(result.get("ai_analysis") or {}),
            1 if result["fallback_used"] else 0,
        ),
    )
    db.commit()
    return {
        **result,
        "id": cur.lastrowid,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def _download_response(data: bytes, filename: str, mimetype: str) -> Response:
    return Response(
        data,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _resolve_analysis_profile(payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Use saved user profile when logged in, else override/fallback to request payload or safe default."""
    base = _get_user_profile(g.user["id"]) if g.get("user") else None
    if base is None:
        base = {
            "age": 27,
            "gender": "Prefer not to say",
            "weight_kg": 70.0,
            "height_cm": 172.0,
            "fitness_goal": "General Fitness",
            "experience_level": "Beginner",
            "available_time_min": 30,
            "workout_location": "Home",
            "equipment": ["None"],
            "limitations": ["None"],
            "preferences": [],
            "days_per_week": 4,
        }
    merged = {**base, **{k: v for k, v in payload.items() if v is not None and v != ""}}
    return validate_profile_input(merged, allow_custom_goal=True)


def _filter_exercises(
    items: list[dict[str, Any]],
    category: str = "",
    difficulty: str = "",
    location: str = "",
    search: str = "",
) -> list[dict[str, Any]]:
    q = search.strip().lower()
    if category and category != "All":
        items = [e for e in items if e["category"] == category]
    if difficulty and difficulty != "All":
        items = [e for e in items if e["difficulty"] == difficulty]
    if location and location != "All":
        items = [e for e in items if e["location"] == location or e["location"] == "Both"]
    if q:
        items = [
            e
            for e in items
            if q in e["name"].lower()
            or q in e["target_muscles"].lower()
            or q in e["category"].lower()
            or any(q in t.lower() for t in e["secondary_tags"])
        ]
    return items


@api_bp.route("/health", methods=["GET"])
def health() -> Any:
    db = get_db()
    rules = db.execute("SELECT COUNT(*) AS c FROM Production_Rules WHERE is_active = 1").fetchone()["c"]
    exercises = db.execute("SELECT COUNT(*) AS c FROM Workout_Exercises").fetchone()["c"]
    return jsonify({"status": "ok", "active_rules": rules, "exercises": exercises})


@api_bp.route("/exercises", methods=["GET"])
def list_exercises() -> Any:
    engine = InferenceEngine(get_db())
    items = _filter_exercises(
        engine.load_exercises(),
        category=request.args.get("category", "").strip(),
        difficulty=request.args.get("difficulty", "").strip(),
        location=request.args.get("location", "").strip(),
        search=request.args.get("search", "").strip(),
    )
    return jsonify({"count": len(items), "exercises": items})


@api_bp.route("/exercises/<int:exercise_id>", methods=["GET"])
def get_exercise(exercise_id: int) -> Any:
    engine = InferenceEngine(get_db())
    for item in engine.load_exercises():
        if item["id"] == exercise_id:
            return jsonify(item)
    return jsonify({"error": "Exercise not found."}), 404


@api_bp.route("/exercises/<int:exercise_id>/analyze", methods=["POST"])
def analyze_exercise_endpoint(exercise_id: int) -> Any:
    """Analyze a single exercise against user biometrics, rules & safety constraints."""
    payload = request.get_json(silent=True) or {}
    cleaned, errors = _resolve_analysis_profile(payload)
    if errors:
        return jsonify({"error": "Validation failed.", "details": errors}), 400
    res = analyze_single_exercise(get_db(), exercise_id, cleaned)
    if res is None:
        return jsonify({"error": "Exercise not found."}), 404
    return jsonify(res)


@api_bp.route("/exercises/analyze-batch", methods=["POST"])
def analyze_exercises_batch_endpoint() -> Any:
    """Rank & analyze a filtered set of exercises using AI body + rule compatibility."""
    payload = request.get_json(silent=True) or {}
    cleaned, errors = _resolve_analysis_profile(payload)
    if errors:
        return jsonify({"error": "Validation failed.", "details": errors}), 400
    res = analyze_exercise_batch(
        get_db(),
        cleaned,
        category=str(payload.get("category") or "All"),
        difficulty=str(payload.get("difficulty") or "All"),
        location=str(payload.get("location") or "All"),
    )
    return jsonify(res)


@api_bp.route("/rules", methods=["GET"])
def list_rules() -> Any:
    engine = InferenceEngine(get_db())
    rules = engine.load_rules(active_only=False)
    category = request.args.get("category", "").strip()
    rule_type = request.args.get("rule_type", "").strip()
    if category and category != "All":
        rules = [r for r in rules if r["category"] == category]
    if rule_type and rule_type != "All":
        rules = [r for r in rules if r["rule_type"] == rule_type]
    return jsonify({"count": len(rules), "rules": rules})


@api_bp.route("/rules/simulate", methods=["POST"])
def simulate_rules() -> Any:
    """Run live AI body analysis + rule engine inference without altering saved data."""
    payload = request.get_json(silent=True) or {}
    cleaned, errors = validate_profile_input(payload, allow_custom_goal=True)
    if errors:
        return jsonify({"error": "Validation failed.", "details": errors}), 400
    variant_seed = int(payload.get("variant_seed", 0) or 0)
    body_focus = str(payload.get("body_focus") or "Auto")
    result = analyze_and_build_plan(get_db(), cleaned, body_focus=body_focus, variant_seed=variant_seed)
    return jsonify(result)


@api_bp.route("/profile", methods=["GET"])
@login_required
def get_profile() -> Any:
    return jsonify({"profile": _get_user_profile(g.user["id"])})


@api_bp.route("/profile", methods=["PUT", "POST"])
@login_required
def upsert_profile() -> Any:
    payload = request.get_json(silent=True) or {}
    cleaned, errors = validate_profile_input(payload)
    if errors:
        return jsonify({"error": "Please correct the highlighted fields.", "details": errors}), 400

    facts = build_working_memory(cleaned)
    db = get_db()
    existing = db.execute(
        "SELECT id FROM Fitness_Profile WHERE user_id = ?", (g.user["id"],)
    ).fetchone()

    if existing:
        db.execute(
            """
            UPDATE Fitness_Profile
            SET age = ?, gender = ?, weight_kg = ?, height_cm = ?,
                bmi = ?, bmi_category = ?, fitness_goal = ?, experience_level = ?,
                available_time_min = ?, workout_location = ?, equipment_json = ?,
                limitations_json = ?, preferences_json = ?, days_per_week = ?,
                updated_at = datetime('now')
            WHERE user_id = ?
            """,
            (
                cleaned["age"], cleaned["gender"], cleaned["weight_kg"], cleaned["height_cm"],
                facts["bmi"], facts["bmi_category"], cleaned["fitness_goal"], cleaned["experience_level"],
                cleaned["available_time_min"], cleaned["workout_location"],
                json.dumps(cleaned["equipment"]), json.dumps(cleaned["limitations"]),
                json.dumps(cleaned["preferences"]), cleaned["days_per_week"], g.user["id"],
            ),
        )
    else:
        db.execute(
            """
            INSERT INTO Fitness_Profile (
                user_id, age, gender, weight_kg, height_cm, bmi, bmi_category,
                fitness_goal, experience_level, available_time_min, workout_location,
                equipment_json, limitations_json, preferences_json, days_per_week
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.user["id"], cleaned["age"], cleaned["gender"], cleaned["weight_kg"], cleaned["height_cm"],
                facts["bmi"], facts["bmi_category"], cleaned["fitness_goal"], cleaned["experience_level"],
                cleaned["available_time_min"], cleaned["workout_location"],
                json.dumps(cleaned["equipment"]), json.dumps(cleaned["limitations"]),
                json.dumps(cleaned["preferences"]), cleaned["days_per_week"],
            ),
        )
    db.commit()

    saved_profile = _get_user_profile(g.user["id"])
    auto_rec = None
    if payload.get("generate_plan", True):
        result = analyze_and_build_plan(db, cleaned, body_focus="Auto", variant_seed=0)
        auto_rec = _persist_recommendation(g.user["id"], result)

    return jsonify(
        {
            "message": "Fitness profile saved and AI body workout generated.",
            "profile": saved_profile,
            "recommendation": auto_rec,
        }
    )


@api_bp.route("/recommendations/latest", methods=["GET"])
@login_required
def latest_recommendation() -> Any:
    return jsonify({"recommendation": _get_latest_recommendation(g.user["id"])})


@api_bp.route("/recommendations/history", methods=["GET"])
@login_required
def recommendation_history() -> Any:
    rows = get_db().execute(
        """
        SELECT id, session_id, generated_at, variant_seed, plan_title, plan_summary,
               estimated_duration_min, estimated_calories, difficulty_level,
               intensity_cap, fallback_used
        FROM Workout_Recommendations
        WHERE user_id = ?
        ORDER BY id DESC LIMIT 15
        """,
        (g.user["id"],),
    ).fetchall()
    return jsonify({"history": [dict(r) for r in rows]})


@api_bp.route("/recommendations/<int:rec_id>", methods=["GET"])
@login_required
def get_recommendation_by_id(rec_id: int) -> Any:
    row = get_db().execute(
        "SELECT * FROM Workout_Recommendations WHERE id = ? AND user_id = ?",
        (rec_id, g.user["id"]),
    ).fetchone()
    if not row:
        return jsonify({"error": "Recommendation not found."}), 404
    return jsonify({"recommendation": _decode_recommendation_row(row)})


@api_bp.route("/recommendations/generate", methods=["POST"])
@login_required
def generate_recommendation() -> Any:
    profile = _get_user_profile(g.user["id"])
    if not profile:
        return jsonify({"error": "Please complete your fitness profile first."}), 400
    payload = request.get_json(silent=True) or {}
    body_focus = str(payload.get("body_focus") or "Auto")
    result = analyze_and_build_plan(get_db(), profile, body_focus=body_focus, variant_seed=0)
    saved = _persist_recommendation(g.user["id"], result)
    return jsonify({"recommendation": saved})


@api_bp.route("/recommendations/regenerate", methods=["POST"])
@login_required
def regenerate_recommendation() -> Any:
    profile = _get_user_profile(g.user["id"])
    if not profile:
        return jsonify({"error": "Please complete your fitness profile first."}), 400
    payload = request.get_json(silent=True) or {}
    body_focus = str(payload.get("body_focus") or "Auto")
    db = get_db()
    latest = db.execute(
        "SELECT variant_seed FROM Workout_Recommendations WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (g.user["id"],),
    ).fetchone()
    next_seed = (int(latest["variant_seed"]) + 1) if latest else 1
    result = analyze_and_build_plan(db, profile, body_focus=body_focus, variant_seed=next_seed)
    saved = _persist_recommendation(g.user["id"], result)
    return jsonify({"recommendation": saved, "variant_seed": next_seed})


@api_bp.route("/recommendations/auto-build", methods=["POST"])
@login_required
def auto_build_body_workout() -> Any:
    """AI auto-builder: analyzes body metrics & builds a targeted workout plan automatically."""
    profile = _get_user_profile(g.user["id"])
    if not profile:
        return jsonify({"error": "Please complete your fitness profile first."}), 400
    payload = request.get_json(silent=True) or {}
    body_focus = str(payload.get("body_focus") or "Auto")
    db = get_db()
    latest = db.execute(
        "SELECT variant_seed FROM Workout_Recommendations WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (g.user["id"],),
    ).fetchone()
    next_seed = (int(latest["variant_seed"]) + 1) if latest else 0
    result = analyze_and_build_plan(db, profile, body_focus=body_focus, variant_seed=next_seed)
    saved = _persist_recommendation(g.user["id"], result)
    return jsonify({"recommendation": saved, "message": f"AI built your {body_focus} workout plan!"})


@api_bp.route("/recommendations/save-simulation", methods=["POST"])
@login_required
def save_simulation_as_plan() -> Any:
    """Persist a live Rule Simulator profile + auto-generated plan into the user's account."""
    payload = request.get_json(silent=True) or {}
    cleaned, errors = validate_profile_input(payload, allow_custom_goal=True)
    if errors:
        return jsonify({"error": "Validation failed.", "details": errors}), 400
    body_focus = str(payload.get("body_focus") or "Auto")
    result = analyze_and_build_plan(get_db(), cleaned, body_focus=body_focus, variant_seed=0)
    saved = _persist_recommendation(g.user["id"], result)
    return jsonify(
        {
            "message": "Simulator workout plan saved to My Plan!",
            "recommendation": saved,
        }
    )


@api_bp.route("/progress", methods=["GET"])
@login_required
def get_progress() -> Any:
    profile = _get_user_profile(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    return jsonify(compute_progress_summary(g.user["id"], days_per_week=days_goal))


@api_bp.route("/progress", methods=["POST"])
@login_required
def log_progress() -> Any:
    payload = request.get_json(silent=True) or {}
    exercise_name = str(payload.get("exercise_name") or "").strip()
    category = str(payload.get("category") or "Cardio").strip()
    status = str(payload.get("status") or "Completed").strip()
    difficulty_completed = str(payload.get("difficulty_completed") or "Beginner").strip()
    notes = str(payload.get("notes") or "").strip()[:300]
    workout_date_raw = str(payload.get("workout_date") or date.today().isoformat()).strip()

    errors: list[str] = []
    if not exercise_name:
        errors.append("Exercise or session name is required.")
    try:
        parsed_date = date.fromisoformat(workout_date_raw)
    except ValueError:
        parsed_date = date.today()
        errors.append("Workout date must be in YYYY-MM-DD format.")
    try:
        duration_min = int(payload.get("duration_min", 0))
        if not (1 <= duration_min <= 240):
            errors.append("Duration must be between 1 and 240 minutes.")
    except (TypeError, ValueError):
        duration_min = 0
        errors.append("Duration must be a valid integer.")
    try:
        calories_burned = int(payload.get("calories_burned", 0))
        if not (0 <= calories_burned <= 3000):
            errors.append("Calories must be between 0 and 3000.")
    except (TypeError, ValueError):
        calories_burned = 0
        errors.append("Calories burned must be a valid number.")

    if status not in ("Completed", "Partial", "Skipped"):
        status = "Completed"
    if errors:
        return jsonify({"error": "Invalid progress entry.", "details": errors}), 400

    db = get_db()
    ex_row = db.execute("SELECT id FROM Workout_Exercises WHERE name = ?", (exercise_name,)).fetchone()
    latest_rec = db.execute(
        "SELECT id FROM Workout_Recommendations WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (g.user["id"],),
    ).fetchone()

    cur = db.execute(
        """
        INSERT INTO Workout_Progress (
            user_id, recommendation_id, exercise_id, exercise_name,
            category, workout_date, day_of_week, duration_min,
            calories_burned, difficulty_completed, status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            g.user["id"],
            latest_rec["id"] if latest_rec else None,
            ex_row["id"] if ex_row else None,
            exercise_name,
            category,
            parsed_date.isoformat(),
            parsed_date.strftime("%A"),
            duration_min,
            calories_burned,
            difficulty_completed,
            status,
            notes,
        ),
    )
    db.commit()

    profile = _get_user_profile(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    return (
        jsonify(
            {
                "id": cur.lastrowid,
                "message": "Workout progress logged!",
                "summary": compute_progress_summary(g.user["id"], days_per_week=days_goal),
            }
        ),
        201,
    )


@api_bp.route("/progress/<int:log_id>", methods=["DELETE"])
@login_required
def delete_progress(log_id: int) -> Any:
    db = get_db()
    cur = db.execute(
        "DELETE FROM Workout_Progress WHERE id = ? AND user_id = ?",
        (log_id, g.user["id"]),
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"error": "Progress entry not found."}), 404
    profile = _get_user_profile(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    return jsonify(
        {
            "message": "Entry deleted.",
            "summary": compute_progress_summary(g.user["id"], days_per_week=days_goal),
        }
    )


@api_bp.route("/schedule/complete-day", methods=["POST"])
@login_required
def complete_schedule_day() -> Any:
    payload = request.get_json(silent=True) or {}
    day_name = str(payload.get("day") or "").strip()
    workout_date_raw = str(payload.get("workout_date") or date.today().isoformat()).strip()
    try:
        parsed_date = date.fromisoformat(workout_date_raw)
    except ValueError:
        parsed_date = date.today()

    db = get_db()
    rec_row = db.execute(
        "SELECT * FROM Workout_Recommendations WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (g.user["id"],),
    ).fetchone()
    if not rec_row:
        return jsonify({"error": "No active workout schedule found."}), 404

    schedule = json.loads(rec_row["weekly_schedule_json"])
    day_plan = next((d for d in schedule if d["day"] == day_name), None)
    if not day_plan:
        return jsonify({"error": f"No schedule entry found for {day_name}."}), 404

    first_cat = day_plan["exercises"][0]["category"] if day_plan["exercises"] else "Cardio"
    db.execute(
        """
        INSERT INTO Workout_Progress (
            user_id, recommendation_id, exercise_id, exercise_name,
            category, workout_date, day_of_week, duration_min,
            calories_burned, difficulty_completed, status, notes
        ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, 'Completed', ?)
        """,
        (
            g.user["id"],
            rec_row["id"],
            f"{day_name} Plan: {day_plan['focus']}",
            first_cat,
            parsed_date.isoformat(),
            day_name,
            max(1, int(day_plan["duration_min"] or 10)),
            int(day_plan["calories"] or 35),
            day_plan["difficulty"],
            "Logged from weekly workout schedule.",
        ),
    )
    db.commit()

    profile = _get_user_profile(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    return jsonify(
        {
            "message": f"Marked {day_name} ({day_plan['focus']}) as completed!",
            "summary": compute_progress_summary(g.user["id"], days_per_week=days_goal),
        }
    )


# ==========================================================================
# PDF & CSV EXPORT ENDPOINTS (ALL REPORTS)
# ==========================================================================

@api_bp.route("/export/plan.<fmt>", methods=["GET"])
@login_required
def export_plan(fmt: str) -> Any:
    rec = _get_latest_recommendation(g.user["id"])
    if not rec:
        return jsonify({"error": "Generate a workout plan first."}), 404
    if fmt == "pdf":
        return _download_response(
            plan_pdf_bytes(rec, user_name=g.user["full_name"]),
            "fitrule_workout_plan.pdf",
            "application/pdf",
        )
    if fmt == "csv":
        return _download_response(plan_csv_bytes(rec), "fitrule_workout_plan.csv", "text/csv; charset=utf-8")
    return jsonify({"error": "Supported formats: pdf, csv."}), 400


@api_bp.route("/export/schedule.<fmt>", methods=["GET"])
@login_required
def export_schedule(fmt: str) -> Any:
    rec = _get_latest_recommendation(g.user["id"])
    if not rec:
        return jsonify({"error": "Generate a workout plan first."}), 404
    if fmt == "pdf":
        return _download_response(
            schedule_pdf_bytes(rec, user_name=g.user["full_name"]),
            "fitrule_weekly_schedule.pdf",
            "application/pdf",
        )
    if fmt == "csv":
        return _download_response(schedule_csv_bytes(rec), "fitrule_weekly_schedule.csv", "text/csv; charset=utf-8")
    return jsonify({"error": "Supported formats: pdf, csv."}), 400


@api_bp.route("/export/progress.<fmt>", methods=["GET"])
@login_required
def export_progress(fmt: str) -> Any:
    profile = _get_user_profile(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    stats = compute_progress_summary(g.user["id"], days_per_week=days_goal)
    if fmt == "pdf":
        return _download_response(
            progress_pdf_bytes(stats, user_name=g.user["full_name"]),
            "fitrule_progress_report.pdf",
            "application/pdf",
        )
    if fmt == "csv":
        return _download_response(progress_csv_bytes(stats), "fitrule_progress_report.csv", "text/csv; charset=utf-8")
    return jsonify({"error": "Supported formats: pdf, csv."}), 400


@api_bp.route("/export/rules.<fmt>", methods=["GET"])
def export_rules(fmt: str) -> Any:
    rules = InferenceEngine(get_db()).load_rules(active_only=False)
    if fmt == "pdf":
        return _download_response(rules_pdf_bytes(rules), "fitrule_production_rules.pdf", "application/pdf")
    if fmt == "csv":
        return _download_response(rules_csv_bytes(rules), "fitrule_production_rules.csv", "text/csv; charset=utf-8")
    return jsonify({"error": "Supported formats: pdf, csv."}), 400


@api_bp.route("/export/exercises.<fmt>", methods=["GET"])
def export_exercises(fmt: str) -> Any:
    category = request.args.get("category", "All").strip()
    difficulty = request.args.get("difficulty", "All").strip()
    location = request.args.get("location", "All").strip()
    search = request.args.get("search", "").strip()
    items = _filter_exercises(
        InferenceEngine(get_db()).load_exercises(),
        category=category,
        difficulty=difficulty,
        location=location,
        search=search,
    )
    if fmt == "pdf":
        label = f"{category} / {difficulty} / {location}"
        return _download_response(exercises_pdf_bytes(items, filter_label=label), "fitrule_exercise_library.pdf", "application/pdf")
    if fmt == "csv":
        return _download_response(exercises_csv_bytes(items), "fitrule_exercise_library.csv", "text/csv; charset=utf-8")
    return jsonify({"error": "Supported formats: pdf, csv."}), 400


@api_bp.route("/export/simulation.<fmt>", methods=["POST"])
def export_simulation(fmt: str) -> Any:
    payload = request.get_json(silent=True) or {}
    cleaned, errors = validate_profile_input(payload, allow_custom_goal=True)
    if errors:
        return jsonify({"error": "Validation failed.", "details": errors}), 400
    body_focus = str(payload.get("body_focus") or "Auto")
    rec = analyze_and_build_plan(get_db(), cleaned, body_focus=body_focus, variant_seed=0)
    who = g.user["full_name"] if g.get("user") else "Rule Simulator User"
    if fmt == "pdf":
        return _download_response(
            plan_pdf_bytes(rec, user_name=who, title_override=f"AI Rule Simulator Report — {rec['plan_title']}"),
            "fitrule_simulation_report.pdf",
            "application/pdf",
        )
    if fmt == "csv":
        return _download_response(plan_csv_bytes(rec), "fitrule_simulation_report.csv", "text/csv; charset=utf-8")
    return jsonify({"error": "Supported formats: pdf, csv."}), 400


@api_bp.route("/export/full-report.pdf", methods=["GET"])
@login_required
def export_full_report() -> Any:
    profile = _get_user_profile(g.user["id"])
    rec = _get_latest_recommendation(g.user["id"])
    days_goal = profile["days_per_week"] if profile else 4
    stats = compute_progress_summary(g.user["id"], days_per_week=days_goal)
    return _download_response(
        full_report_pdf_bytes(g.user["full_name"], profile, rec, stats),
        "fitrule_full_fitness_report.pdf",
        "application/pdf",
    )
