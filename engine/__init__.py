"""Production rule-based expert system inference engine package."""

from .ai_analyzer import (
    BODY_FOCUS_OPTIONS,
    analyze_and_build_plan,
    analyze_exercise_batch,
    analyze_single_exercise,
    compute_body_analysis,
)
from .facts import (
    EQUIPMENT_OPTIONS,
    EXPERIENCE_OPTIONS,
    GOAL_OPTIONS,
    LIMITATION_OPTIONS,
    LOCATION_OPTIONS,
    PREFERENCE_OPTIONS,
    build_working_memory,
    compute_bmi,
    validate_profile_input,
)
from .rule_engine import InferenceEngine, evaluate_condition
from .scheduler import build_weekly_schedule

__all__ = [
    "BODY_FOCUS_OPTIONS",
    "EQUIPMENT_OPTIONS",
    "EXPERIENCE_OPTIONS",
    "GOAL_OPTIONS",
    "LIMITATION_OPTIONS",
    "LOCATION_OPTIONS",
    "PREFERENCE_OPTIONS",
    "InferenceEngine",
    "analyze_and_build_plan",
    "analyze_exercise_batch",
    "analyze_single_exercise",
    "build_weekly_schedule",
    "build_working_memory",
    "compute_bmi",
    "compute_body_analysis",
    "evaluate_condition",
    "validate_profile_input",
]
