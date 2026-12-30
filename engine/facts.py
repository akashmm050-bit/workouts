"""Working memory construction and input validation for the expert system."""

from __future__ import annotations

from typing import Any

GOAL_OPTIONS = [
    "Weight Loss",
    "Muscle Gain",
    "Endurance",
    "Flexibility",
    "General Fitness",
    "Stress Relief",
]

EXPERIENCE_OPTIONS = ["Beginner", "Intermediate", "Advanced"]
LOCATION_OPTIONS = ["Home", "Gym"]
GENDER_OPTIONS = ["Prefer not to say", "Female", "Male", "Non-binary"]

EQUIPMENT_OPTIONS = [
    "None",
    "Yoga Mat",
    "Dumbbells",
    "Resistance Bands",
    "Jump Rope",
    "Kettlebell",
    "Pull-up Bar",
    "Barbell",
    "Gym Machines",
]

LIMITATION_OPTIONS = [
    "None",
    "Knee Pain",
    "Back Pain",
    "Shoulder Injury",
    "High Blood Pressure",
    "Asthma",
    "Wrist Pain",
]

PREFERENCE_OPTIONS = [
    "Low Impact",
    "No Jumping",
    "High Energy",
    "Calm & Mindful",
    "Morning Routine",
    "Outdoor",
]


def _normalize_list(raw: Any, allowed: list[str] | None = None, default_none: bool = False) -> list[str]:
    """Normalize incoming list/comma-string selections cleanly."""
    if raw is None:
        items: list[str] = []
    elif isinstance(raw, str):
        items = [part.strip() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, (list, tuple, set)):
        items = [str(part).strip() for part in raw if str(part).strip()]
    else:
        items = []

    if allowed is not None:
        allowed_set = set(allowed)
        items = [item for item in items if item in allowed_set]

    # Deduplicate while preserving order
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            cleaned.append(item)

    if default_none:
        if not cleaned:
            return ["None"]
        if len(cleaned) > 1 and "None" in cleaned:
            cleaned = [x for x in cleaned if x != "None"]
    return cleaned


def compute_bmi(weight_kg: float, height_cm: float) -> tuple[float, str]:
    """Compute Body Mass Index and clinical category."""
    height_m = height_cm / 100.0
    bmi = round(weight_kg / (height_m * height_m), 1)
    if bmi < 18.5:
        category = "Underweight"
    elif bmi < 25.0:
        category = "Normal"
    elif bmi < 30.0:
        category = "Overweight"
    else:
        category = "Obese"
    return bmi, category


def validate_profile_input(payload: dict[str, Any], allow_custom_goal: bool = False) -> tuple[dict[str, Any], list[str]]:
    """Validate and sanitize a fitness profile dictionary.

    Returns (cleaned_profile, list_of_error_messages).
    """
    errors: list[str] = []

    try:
        age = int(payload.get("age", 0))
        if not (13 <= age <= 100):
            errors.append("Age must be between 13 and 100 years.")
    except (TypeError, ValueError):
        age = 0
        errors.append("Age must be a valid whole number.")

    gender = str(payload.get("gender") or "Prefer not to say").strip()
    if gender not in GENDER_OPTIONS:
        gender = "Prefer not to say"

    try:
        weight_kg = float(payload.get("weight_kg", 0))
        if not (25.0 <= weight_kg <= 300.0):
            errors.append("Weight must be between 25 kg and 300 kg.")
    except (TypeError, ValueError):
        weight_kg = 0.0
        errors.append("Weight must be a valid number in kilograms.")

    try:
        height_cm = float(payload.get("height_cm", 0))
        if not (100.0 <= height_cm <= 250.0):
            errors.append("Height must be between 100 cm and 250 cm.")
    except (TypeError, ValueError):
        height_cm = 0.0
        errors.append("Height must be a valid number in centimeters.")

    fitness_goal = str(payload.get("fitness_goal") or "").strip()
    if not fitness_goal:
        errors.append("Please select a primary fitness goal.")
    elif not allow_custom_goal and fitness_goal not in GOAL_OPTIONS:
        errors.append(f"Invalid fitness goal '{fitness_goal}'.")

    experience_level = str(payload.get("experience_level") or "").strip()
    if experience_level not in EXPERIENCE_OPTIONS:
        errors.append("Experience level must be Beginner, Intermediate, or Advanced.")

    try:
        available_time_min = int(payload.get("available_time_min", 0))
        if not (10 <= available_time_min <= 180):
            errors.append("Available workout time must be between 10 and 180 minutes.")
    except (TypeError, ValueError):
        available_time_min = 0
        errors.append("Available workout time must be a valid whole number.")

    workout_location = str(payload.get("workout_location") or "").strip()
    if workout_location not in LOCATION_OPTIONS:
        errors.append("Workout location must be Home or Gym.")

    try:
        days_per_week = int(payload.get("days_per_week", 4))
        if not (2 <= days_per_week <= 7):
            errors.append("Preferred workout days per week must be between 2 and 7.")
    except (TypeError, ValueError):
        days_per_week = 4
        errors.append("Workout days per week must be a valid number (2–7).")

    equipment = _normalize_list(payload.get("equipment"), EQUIPMENT_OPTIONS, default_none=True)
    limitations = _normalize_list(payload.get("limitations"), LIMITATION_OPTIONS, default_none=True)
    preferences = _normalize_list(payload.get("preferences"), PREFERENCE_OPTIONS, default_none=False)

    cleaned = {
        "age": age,
        "gender": gender,
        "weight_kg": round(weight_kg, 1),
        "height_cm": round(height_cm, 1),
        "fitness_goal": fitness_goal,
        "experience_level": experience_level,
        "available_time_min": available_time_min,
        "workout_location": workout_location,
        "equipment": equipment,
        "limitations": limitations,
        "preferences": preferences,
        "days_per_week": days_per_week,
    }
    return cleaned, errors


def build_working_memory(profile: dict[str, Any]) -> dict[str, Any]:
    """Derive enriched expert-system working memory facts from raw profile inputs."""
    weight_kg = float(profile.get("weight_kg", 70.0))
    height_cm = float(profile.get("height_cm", 170.0))
    age = int(profile.get("age", 28))
    gender = str(profile.get("gender") or "Prefer not to say")
    goal = str(profile.get("fitness_goal") or "General Fitness")
    experience = str(profile.get("experience_level") or "Beginner")
    time_min = int(profile.get("available_time_min", 30))
    location = str(profile.get("workout_location") or "Home")
    days_per_week = int(profile.get("days_per_week", 4))

    equipment = _normalize_list(profile.get("equipment"), default_none=True)
    limitations = _normalize_list(profile.get("limitations"), default_none=True)
    preferences = _normalize_list(profile.get("preferences"), default_none=False)

    bmi, bmi_category = compute_bmi(weight_kg, height_cm)

    if age < 20:
        age_group = "Youth"
    elif age < 35:
        age_group = "Young Adult"
    elif age < 50:
        age_group = "Adult"
    elif age < 60:
        age_group = "Mature Adult"
    else:
        age_group = "Senior"

    if time_min <= 20:
        time_tier = "Express (<=20 min)"
    elif time_min <= 35:
        time_tier = "Short (21-35 min)"
    elif time_min <= 50:
        time_tier = "Standard (36-50 min)"
    else:
        time_tier = "Extended (>50 min)"

    non_none_equipment = [item for item in equipment if item != "None"]
    non_none_limitations = [item for item in limitations if item != "None"]

    # Mifflin-St Jeor BMR estimate (using midpoint offset when undisclosed)
    base_bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age
    if gender == "Male":
        bmr = round(base_bmr + 5)
    elif gender == "Female":
        bmr = round(base_bmr - 161)
    else:
        bmr = round(base_bmr - 78)

    has_no_equipment = len(non_none_equipment) == 0
    has_gym_access = location == "Gym" or "Gym Machines" in equipment or "Barbell" in equipment
    has_limitations = len(non_none_limitations) > 0

    return {
        "age": age,
        "gender": gender,
        "weight_kg": round(weight_kg, 1),
        "height_cm": round(height_cm, 1),
        "bmi": bmi,
        "bmi_category": bmi_category,
        "age_group": age_group,
        "bmr_kcal": bmr,
        "fitness_goal": goal,
        "experience_level": experience,
        "available_time_min": time_min,
        "time_tier": time_tier,
        "workout_location": location,
        "equipment": equipment,
        "limitations": limitations,
        "preferences": preferences,
        "days_per_week": days_per_week,
        "has_no_equipment": has_no_equipment,
        "has_gym_access": has_gym_access,
        "has_limitations": has_limitations,
    }
