"""AI Body Analyzer, Auto-Workout Builder, and Single/Set Exercise Compatibility Analyzer."""

from __future__ import annotations

import sqlite3
from typing import Any

from .facts import build_working_memory
from .rule_engine import DIFFICULTY_RANK, InferenceEngine, evaluate_condition
from .scheduler import build_weekly_schedule

BODY_FOCUS_OPTIONS = [
    "Auto",
    "Full Body",
    "Upper Body",
    "Lower Body",
    "Core & Stability",
    "Fat Loss & Cardio",
    "Mobility & Posture",
]

FOCUS_KEYWORDS: dict[str, set[str]] = {
    "Upper Body": {"chest", "triceps", "biceps", "deltoids", "shoulders", "lats", "latissimus", "rhomboids", "back", "traps", "upper-body", "pectoralis", "forearms"},
    "Lower Body": {"quadriceps", "glutes", "hamstrings", "calves", "thighs", "lower-body", "adductors", "hip", "legs"},
    "Core & Stability": {"core", "abdominis", "obliques", "spine", "multifidus", "stability", "balance", "posture"},
    "Fat Loss & Cardio": {"cardio", "weight-loss", "hiit", "fat-burn", "endurance", "cardiovascular", "aerobic", "conditioning"},
    "Mobility & Posture": {"mobility", "flexibility", "yoga", "stretch", "thoracic", "posture", "recovery", "calm", "breathing", "hip"},
}


def compute_body_analysis(
    facts: dict[str, Any],
    intensity_cap: str = "Normal",
    matched_rules: list[dict[str, Any]] | None = None,
    body_focus: str = "Auto",
) -> dict[str, Any]:
    """Derive comprehensive body-specific AI fitness & nutrition insights."""
    bmi = float(facts["bmi"])
    bmi_cat = facts["bmi_category"]
    weight_kg = float(facts["weight_kg"])
    age = int(facts["age"])
    goal = facts["fitness_goal"]
    exp = facts["experience_level"]
    time_min = int(facts["available_time_min"])
    days = int(facts["days_per_week"])
    bmr = int(facts["bmr_kcal"])

    # Activity multiplier from weekly training days
    if days <= 2:
        multiplier = 1.32
        activity_label = "Lightly Active (2 days/wk)"
    elif days <= 3:
        multiplier = 1.40
        activity_label = "Moderately Active (3 days/wk)"
    elif days <= 5:
        multiplier = 1.55
        activity_label = "Active Training (4–5 days/wk)"
    else:
        multiplier = 1.70
        activity_label = "High-Volume Athlete (6–7 days/wk)"

    tdee = round(bmr * multiplier)

    # Archetype & caloric guidance
    if bmi < 18.5:
        archetype = "Lean Mass & Strength Builder"
        kcal_target = f"{tdee + 250}–{tdee + 350} kcal/day (mild surplus)"
        protein_g = f"{round(weight_kg * 1.6)}–{round(weight_kg * 2.0)} g/day"
        body_note = (
            "Your BMI is in the underweight range. Prioritize progressive resistance training "
            "with full 90–120s rest periods while keeping excessive high-burn cardio limited."
        )
    elif bmi >= 30.0:
        archetype = "Joint-Safe Metabolic Conditioning"
        kcal_target = f"{max(1200, tdee - 450)}–{max(1300, tdee - 300)} kcal/day (gentle deficit)"
        protein_g = f"{round(weight_kg * 1.3)}–{round(weight_kg * 1.6)} g/day"
        body_note = (
            "Prioritizes low-impact aerobic conditioning and foundational strength to protect knees, "
            "ankles, and lower back while maximizing sustainable fat loss."
        )
    elif goal == "Weight Loss":
        archetype = "Fat-Loss & Lean Tone"
        kcal_target = f"{max(1200, tdee - 400)}–{max(1300, tdee - 250)} kcal/day (sustainable deficit)"
        protein_g = f"{round(weight_kg * 1.5)}–{round(weight_kg * 1.9)} g/day"
        body_note = (
            "Balances elevated heart-rate calorie burn with resistance exercises to preserve lean "
            "muscle tissue during a steady caloric deficit."
        )
    elif goal == "Muscle Gain":
        archetype = "Hypertrophy & Progressive Overload"
        kcal_target = f"{tdee + 180}–{tdee + 300} kcal/day (lean surplus)"
        protein_g = f"{round(weight_kg * 1.6)}–{round(weight_kg * 2.1)} g/day"
        body_note = (
            "Focuses on compound multi-joint resistance movements, controlled tempos, and adequate "
            "recovery between sessions to stimulate steady muscle growth."
        )
    elif goal == "Endurance":
        archetype = "Aerobic Capacity & Stamina Engine"
        kcal_target = f"{tdee - 50}–{tdee + 150} kcal/day (performance fueling)"
        protein_g = f"{round(weight_kg * 1.3)}–{round(weight_kg * 1.7)} g/day"
        body_note = (
            "Pairs sustained tempo conditioning with structured interval peaks and mobility recovery "
            "to expand VO2 efficiency and muscular stamina."
        )
    elif goal in ("Flexibility", "Stress Relief"):
        archetype = "Mobility, Posture & Nervous-System Reset"
        kcal_target = f"{tdee - 100}–{tdee + 100} kcal/day (balanced maintenance)"
        protein_g = f"{round(weight_kg * 1.2)}–{round(weight_kg * 1.5)} g/day"
        body_note = (
            "Emphasizes controlled breathing, joint range-of-motion openers, and gentle core control "
            "to reduce tension and improve daily movement quality."
        )
    else:
        archetype = "Balanced Functional Athleticism"
        kcal_target = f"{tdee - 100}–{tdee + 100} kcal/day (maintenance)"
        protein_g = f"{round(weight_kg * 1.3)}–{round(weight_kg * 1.7)} g/day"
        body_note = (
            "Distributes effort across cardiovascular endurance, baseline strength, core stability, "
            "and flexibility for well-rounded long-term fitness."
        )

    # Tanaka formula for estimated Max Heart Rate
    max_hr = round(208 - 0.7 * age)
    if intensity_cap == "Low-Moderate":
        hr_low, hr_high = round(max_hr * 0.50), round(max_hr * 0.65)
        hr_zone_label = "Zone 1–2 (Gentle Recovery / Base)"
    elif intensity_cap == "Moderate":
        hr_low, hr_high = round(max_hr * 0.58), round(max_hr * 0.72)
        hr_zone_label = "Zone 2 (Safe Steady Aerobic)"
    elif goal in ("Flexibility", "Stress Relief"):
        hr_low, hr_high = round(max_hr * 0.45), round(max_hr * 0.60)
        hr_zone_label = "Zone 1 (Calm Parasympathetic)"
    elif goal in ("Endurance", "Weight Loss"):
        hr_low, hr_high = round(max_hr * 0.65), round(max_hr * 0.80)
        hr_zone_label = "Zone 2–3 (Fat-Burn / Aerobic Conditioning)"
    else:
        hr_low, hr_high = round(max_hr * 0.60), round(max_hr * 0.75)
        hr_zone_label = "Zone 2 (Controlled Strength / Recovery)"

    # Hydration & sleep recovery guidance
    hydration_l = round(max(1.8, weight_kg * 0.033 + (0.35 if time_min >= 40 else 0.15)), 1)
    if exp == "Advanced" and days >= 5:
        sleep_target = "8–9 hours/night"
        rest_days = max(1, 7 - days)
    elif age >= 50:
        sleep_target = "7.5–8.5 hours/night"
        rest_days = max(2, 7 - days)
    else:
        sleep_target = "7–8.5 hours/night"
        rest_days = max(1, 7 - days)

    # Optimal split suggestion
    if body_focus and body_focus != "Auto":
        recommended_split = f"{body_focus} Focused Rotation"
    elif goal in ("Flexibility", "Stress Relief"):
        recommended_split = "Daily Mobility, Yoga & Breathwork Flow"
    elif days <= 3:
        recommended_split = "Full-Body Efficiency Split"
    elif goal == "Muscle Gain" and exp != "Beginner" and days >= 4:
        recommended_split = "Upper / Lower Hypertrophy Split"
    elif goal == "Endurance":
        recommended_split = "Aerobic Base + Interval Threshold Split"
    else:
        recommended_split = "Hybrid Cardio, Strength & Recovery Split"

    safety_count = sum(1 for r in (matched_rules or []) if r.get("rule_type") == "SAFETY")
    coaching_steps = [
        f"Warm up 4–6 minutes before starting; keep target heart rate near {hr_low}–{hr_high} bpm.",
        f"Drink roughly {hydration_l} L water daily (+300–500 mL around active workouts).",
        f"Aim for {sleep_target} of sleep with {rest_days} rest/active-recovery day(s) weekly.",
    ]
    if safety_count > 0:
        coaching_steps.insert(
            0,
            f"{safety_count} active safety rule(s) customized your routine — stop immediately if any joint pain or dizziness arises.",
        )

    # Readiness / personalization confidence score (deterministic)
    readiness = 94
    if facts.get("has_limitations"):
        readiness = 88
    if exp == "Beginner" and time_min <= 20:
        readiness = min(readiness, 91)

    return {
        "archetype": archetype,
        "body_focus": body_focus or "Auto",
        "bmi": bmi,
        "bmi_category": bmi_cat,
        "bmr_kcal": bmr,
        "tdee_kcal": tdee,
        "activity_label": activity_label,
        "daily_calorie_target": kcal_target,
        "protein_target": protein_g,
        "hydration_liters": hydration_l,
        "sleep_target": sleep_target,
        "estimated_max_hr": max_hr,
        "target_hr_zone": f"{hr_low}–{hr_high} bpm",
        "hr_zone_label": hr_zone_label,
        "recommended_split": recommended_split,
        "readiness_score": readiness,
        "body_note": body_note,
        "coaching_steps": coaching_steps,
    }


def _matches_body_focus(ex: dict[str, Any], body_focus: str) -> bool:
    if not body_focus or body_focus in ("Auto", "Full Body"):
        return True
    keywords = FOCUS_KEYWORDS.get(body_focus, set())
    haystack = (
        f"{ex['target_muscles']} {ex['category']} {' '.join(ex['secondary_tags'])}"
    ).lower()
    return any(kw in haystack for kw in keywords)


def analyze_and_build_plan(
    conn: sqlite3.Connection,
    profile: dict[str, Any],
    body_focus: str = "Auto",
    variant_seed: int = 0,
) -> dict[str, Any]:
    """Run rule engine inference and enrich with AI body analysis & focus tailoring."""
    if body_focus not in BODY_FOCUS_OPTIONS:
        body_focus = "Auto"

    engine = InferenceEngine(conn)
    result = engine.recommend(profile, variant_seed=variant_seed)

    # If user picked a specific body focus (not Auto / Full Body), prioritize matching safe exercises
    if body_focus not in ("Auto", "Full Body"):
        all_exercises = engine.load_exercises()
        facts = result["derived_facts"]
        user_eq = set(facts["equipment"])
        user_lim = {l for l in facts["limitations"] if l != "None"}
        excluded_names = {
            ex_name
            for c in result["conflict_resolution"]
            for ex_name in c.get("exercises_removed", [])
        }
        low_impact_req = any(
            r["rule_code"] in ("R19", "R20", "R27", "R17")
            for r in result["matched_rules"]
        )
        bodyweight_req = any(r["rule_code"] == "R04" for r in result["matched_rules"])
        diff_cap = (
            1
            if result["intensity_cap"] == "Low-Moderate"
            else (2 if result["intensity_cap"] == "Moderate" else DIFFICULTY_RANK.get(facts["experience_level"], 1) + 1)
        )

        safe_focus_pool = []
        for ex in all_exercises:
            if ex["name"] in excluded_names:
                continue
            if user_lim & set(ex["contraindications"]):
                continue
            if low_impact_req and not ex["is_low_impact"]:
                continue
            if facts["workout_location"] == "Home" and ex["location"] == "Gym":
                continue
            req_eq = [e for e in ex["equipment_required"] if e != "None"]
            if bodyweight_req and req_eq:
                continue
            if req_eq and not set(req_eq).issubset(user_eq):
                continue
            if DIFFICULTY_RANK.get(ex["difficulty"], 1) > diff_cap:
                continue
            if _matches_body_focus(ex, body_focus):
                safe_focus_pool.append(ex)

        if safe_focus_pool:
            # Rotate deterministically for variety
            shift = variant_seed % len(safe_focus_pool)
            safe_focus_pool = safe_focus_pool[shift:] + safe_focus_pool[:shift]
            target_count = min(len(safe_focus_pool), 3 if facts["available_time_min"] <= 20 else 5)
            chosen = safe_focus_pool[:target_count]
            budget = min(20, int(facts["available_time_min"])) if any(r["rule_code"] == "R06" for r in result["matched_rules"]) else int(facts["available_time_min"])
            raw_sum = sum(max(1, int(e["duration_min"])) for e in chosen)
            if raw_sum <= budget:
                durs = [int(e["duration_min"]) for e in chosen]
            else:
                scaled = [e["duration_min"] * (budget / raw_sum) for e in chosen]
                durs = [max(3, int(v)) for v in scaled]
                while sum(durs) > budget:
                    i_max = max(range(len(durs)), key=lambda i: durs[i])
                    if durs[i_max] <= 1:
                        break
                    durs[i_max] -= 1
                leftover = budget - sum(durs)
                for i in sorted(range(len(chosen)), key=lambda idx: -(scaled[idx] - int(scaled[idx]))):
                    if leftover <= 0:
                        break
                    durs[i] += 1
                    leftover -= 1

            anchor_code = result["matched_rules"][0]["rule_code"] if result["matched_rules"] else "R99"
            new_exercises = []
            for ex, assigned_dur in zip(chosen, durs):
                ratio = assigned_dur / max(1, int(ex["duration_min"]))
                new_exercises.append(
                    {
                        **ex,
                        "assigned_duration_min": assigned_dur,
                        "assigned_calories": max(15, round(ex["calories_per_session"] * ratio)),
                        "matched_rule_codes": sorted({anchor_code, "AI-BODY"}),
                        "why_recommended": f"Selected by AI Body Focus ({body_focus}) while honoring all safety & constraint rules ({anchor_code}).",
                        "time_adjusted": assigned_dur < int(ex["duration_min"]),
                    }
                )
            result["exercises"] = new_exercises
            result["estimated_duration_min"] = sum(e["assigned_duration_min"] for e in new_exercises)
            result["estimated_calories"] = sum(e["assigned_calories"] for e in new_exercises)
            result["plan_title"] = f"{body_focus} AI-Tailored Plan" + (
                f" · Variation #{variant_seed + 1}" if variant_seed > 0 else ""
            )
            result["weekly_schedule"] = build_weekly_schedule(
                daily_exercises=new_exercises,
                eligible_pool=safe_focus_pool + result["exercises"],
                days_per_week=facts["days_per_week"],
                fitness_goal=facts["fitness_goal"],
                experience_level=facts["experience_level"],
                time_budget_min=budget,
                variant_seed=variant_seed,
            )

    body_analysis = compute_body_analysis(
        facts=result["derived_facts"],
        intensity_cap=result["intensity_cap"],
        matched_rules=result["matched_rules"],
        body_focus=body_focus,
    )
    result["ai_analysis"] = body_analysis
    return result


def analyze_single_exercise(
    conn: sqlite3.Connection,
    exercise_id: int,
    profile: dict[str, Any],
) -> dict[str, Any] | None:
    """Evaluate a single exercise against user biometrics, rules, and safety constraints."""
    engine = InferenceEngine(conn)
    all_exercises = engine.load_exercises()
    exercise = next((e for e in all_exercises if e["id"] == exercise_id), None)
    if exercise is None:
        return None

    facts = build_working_memory(profile)
    rules = engine.load_rules(active_only=True)
    user_eq = set(facts["equipment"])
    user_lim = {l for l in facts["limitations"] if l != "None"}
    exp_rank = DIFFICULTY_RANK.get(facts["experience_level"], 1)
    ex_rank = DIFFICULTY_RANK.get(exercise["difficulty"], 1)

    supporting_rules: list[dict[str, Any]] = []
    blocking_rules: list[dict[str, Any]] = []

    for rule in rules:
        if rule["rule_type"] == "FALLBACK":
            continue
        if not evaluate_condition(rule["condition"], facts):
            continue
        act = rule["action"]
        if (
            exercise["name"] in act.get("exclude_exercises", [])
            or (act.get("exclude_contraindication") in exercise["contraindications"])
            or (act.get("low_impact_only") and not exercise["is_low_impact"])
            or (act.get("bodyweight_only") and any(eq != "None" for eq in exercise["equipment_required"]))
            or (act.get("home_compatible_only") and exercise["location"] == "Gym")
        ):
            blocking_rules.append(
                {
                    "rule_code": rule["rule_code"],
                    "name": rule["name"],
                    "priority": rule["priority"],
                    "rule_type": rule["rule_type"],
                    "reason": rule["explanation"],
                }
            )
        elif (
            exercise["name"] in act.get("recommend_exercises", [])
            or exercise["name"] in act.get("boost_exercises", [])
            or exercise["category"] in act.get("primary_categories", [])
        ):
            supporting_rules.append(
                {
                    "rule_code": rule["rule_code"],
                    "name": rule["name"],
                    "priority": rule["priority"],
                    "rule_type": rule["rule_type"],
                    "reason": rule["explanation"],
                }
            )

    # Check direct hardware/location/contraindication compatibility
    direct_contras = sorted(user_lim & set(exercise["contraindications"]))
    missing_eq = [e for e in exercise["equipment_required"] if e != "None" and e not in user_eq]
    location_mismatch = facts["workout_location"] == "Home" and exercise["location"] == "Gym"

    # Compute Compatibility Score (0 - 100)
    score = 72
    if supporting_rules:
        score += min(22, 10 + 4 * len(supporting_rules))
    if ex_rank == exp_rank:
        score += 8
    elif ex_rank > exp_rank:
        score -= 14 * (ex_rank - exp_rank)
    else:
        score += 2
    if facts["bmi"] >= 30 and not exercise["is_low_impact"]:
        score -= 22
    if facts["age"] >= 55 and not exercise["is_low_impact"]:
        score -= 20
    if facts["available_time_min"] <= 20 and exercise["is_short_friendly"]:
        score += 5
    if missing_eq:
        score -= 22
    if location_mismatch:
        score -= 24
    if direct_contras or any(b["rule_type"] == "SAFETY" for b in blocking_rules):
        score = min(score, 22)
    elif blocking_rules:
        score = min(score, 48)

    score = max(5, min(99, score))

    if direct_contras or any(b["rule_type"] == "SAFETY" for b in blocking_rules):
        verdict = "Avoid — Safety Conflict"
        tone = "red"
    elif location_mismatch or missing_eq or any(b["rule_type"] == "CONSTRAINT" for b in blocking_rules):
        verdict = "Modify / Equipment Gap"
        tone = "amber"
    elif score >= 85:
        verdict = "Optimal Match"
        tone = "green"
    elif score >= 68:
        verdict = "Good Fit"
        tone = "sky"
    else:
        verdict = "Modify & Scale"
        tone = "amber"

    # Weight-adjusted calorie estimate relative to 70 kg baseline
    adj_kcal = max(15, round(exercise["calories_per_session"] * (facts["weight_kg"] / 70.0)))

    # Personalized prescription
    if ex_rank > exp_rank:
        prescription = f"Scaled for {facts['experience_level']}: Start with 2 lighter sets (lower tempo, +20s rest) before matching '{exercise['sets_reps']}'."
    elif facts["bmi"] < 18.5 and facts["fitness_goal"] == "Muscle Gain":
        prescription = f"{exercise['sets_reps']} — extend rest to {max(90, exercise['rest_seconds'])}s to preserve energy for lean mass gain."
    elif facts["age"] >= 50:
        prescription = f"{exercise['sets_reps']} — perform a 3-min gentle joint warm-up first and focus on controlled breathing."
    else:
        prescription = exercise["sets_reps"]

    ai_insights = [
        f"Estimated energy expenditure adjusted for {facts['weight_kg']} kg body weight: ~{adj_kcal} kcal in {exercise['duration_min']} min.",
        f"Experience alignment: Exercise is {exercise['difficulty']} vs your {facts['experience_level']} level.",
    ]
    if direct_contras:
        ai_insights.append(
            f"Safety alert: Contraindicated for {', '.join(direct_contras)}. Choose a low-impact alternative below."
        )
    elif facts["bmi"] >= 30 and exercise["is_low_impact"]:
        ai_insights.append(
            "Joint-friendly pick: Low-impact profile works well for BMI >= 30 without harsh knee/ankle loading."
        )
    elif facts["bmi"] >= 30 and not exercise["is_low_impact"]:
        ai_insights.append(
            "BMI joint note: High-impact landing forces may feel stressful; consider stepping instead of jumping."
        )
    if missing_eq:
        ai_insights.append(f"Missing equipment: Requires {', '.join(missing_eq)}.")
    if location_mismatch:
        ai_insights.append("Location note: Marked Gym-only while your current setting is Home.")
    if supporting_rules:
        ai_insights.append(
            f"Directly supported by {len(supporting_rules)} active rule(s): {', '.join(r['rule_code'] for r in supporting_rules[:4])}."
        )

    # Suggest up to 3 safer/matching alternatives
    alternatives = []
    for cand in all_exercises:
        if cand["id"] == exercise["id"]:
            continue
        if user_lim & set(cand["contraindications"]):
            continue
        if facts["workout_location"] == "Home" and cand["location"] == "Gym":
            continue
        req = [e for e in cand["equipment_required"] if e != "None"]
        if req and not set(req).issubset(user_eq):
            continue
        if any(b["rule_type"] == "SAFETY" for b in blocking_rules) and not cand["is_low_impact"]:
            continue
        same_cat = 1 if cand["category"] == exercise["category"] else 0
        diff_dist = abs(DIFFICULTY_RANK.get(cand["difficulty"], 1) - exp_rank)
        alternatives.append((-(same_cat * 10 - diff_dist), cand))
    alternatives.sort(key=lambda x: x[0])

    return {
        "exercise": exercise,
        "profile_snapshot": {
            "bmi": facts["bmi"],
            "bmi_category": facts["bmi_category"],
            "fitness_goal": facts["fitness_goal"],
            "experience_level": facts["experience_level"],
            "workout_location": facts["workout_location"],
            "limitations": facts["limitations"],
            "weight_kg": facts["weight_kg"],
        },
        "compatibility_score": score,
        "verdict": verdict,
        "verdict_tone": tone,
        "weight_adjusted_calories": adj_kcal,
        "personalized_prescription": prescription,
        "supporting_rules": supporting_rules,
        "blocking_rules": blocking_rules,
        "ai_insights": ai_insights,
        "alternatives": [
            {
                "id": c["id"],
                "name": c["name"],
                "category": c["category"],
                "difficulty": c["difficulty"],
                "duration_min": c["duration_min"],
                "is_low_impact": c["is_low_impact"],
            }
            for _s, c in alternatives[:3]
        ],
    }


def analyze_exercise_batch(
    conn: sqlite3.Connection,
    profile: dict[str, Any],
    category: str = "All",
    difficulty: str = "All",
    location: str = "All",
) -> dict[str, Any]:
    """Score & rank exercises in a filtered library view against user profile."""
    engine = InferenceEngine(conn)
    items = engine.load_exercises()
    if category and category != "All":
        items = [e for e in items if e["category"] == category]
    if difficulty and difficulty != "All":
        items = [e for e in items if e["difficulty"] == difficulty]
    if location and location != "All":
        items = [e for e in items if e["location"] == location or e["location"] == "Both"]

    scored = []
    for ex in items:
        res = analyze_single_exercise(conn, ex["id"], profile)
        if res:
            scored.append(
                {
                    "id": ex["id"],
                    "name": ex["name"],
                    "category": ex["category"],
                    "difficulty": ex["difficulty"],
                    "duration_min": ex["duration_min"],
                    "score": res["compatibility_score"],
                    "verdict": res["verdict"],
                    "verdict_tone": res["verdict_tone"],
                    "weight_adjusted_calories": res["weight_adjusted_calories"],
                }
            )
    scored.sort(key=lambda x: (-x["score"], x["name"]))
    top_picks = [s for s in scored if s["verdict_tone"] in ("green", "sky")][:5]
    avoid_list = [s for s in scored if s["verdict_tone"] == "red"]
    facts = build_working_memory(profile)
    return {
        "analyzed_count": len(scored),
        "top_picks": top_picks,
        "avoid_list": avoid_list,
        "all_ranked": scored,
        "summary": (
            f"Analyzed {len(scored)} exercise(s) for BMI {facts['bmi']} ({facts['bmi_category']}), "
            f"{facts['fitness_goal']} ({facts['experience_level']}), {facts['workout_location']}. "
            f"Found {len(top_picks)} top recommendation(s) and {len(avoid_list)} safety conflict(s)."
        ),
    }
