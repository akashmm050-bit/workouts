"""Weekly 7-day personalized workout schedule generator."""

from __future__ import annotations

from typing import Any

WEEKDAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

# Preferred active training day indices for each days_per_week setting (spread for recovery)
ACTIVE_DAY_PATTERNS = {
    2: {0, 3},
    3: {0, 2, 4},
    4: {0, 1, 3, 5},
    5: {0, 1, 2, 4, 5},
    6: {0, 1, 2, 3, 4, 5},
    7: {0, 1, 2, 3, 4, 5, 6},
}

FOCUS_ROTATIONS = {
    "Weight Loss": ["Fat-Burn Cardio", "Strength & Metabolic", "Steady Aerobic", "Full-Body Circuit", "Active Core & Mobility", "Endurance Burn"],
    "Muscle Gain": ["Upper / Full Compound", "Lower Body & Core", "Push & Stability", "Posterior Chain & Back", "Hypertrophy Mix", "Strength Accessories"],
    "Endurance": ["Aerobic Base", "Interval Tempo", "Core & Stamina", "Threshold Conditioning", "Steady Distance", "Hybrid Cardio"],
    "Flexibility": ["Mobility Flow", "Yoga & Balance", "Deep Stretch", "Spine & Hip Care", "Restorative Flow", "Full-Body Lengthen"],
    "General Fitness": ["Full-Body Balance", "Cardio & Core", "Functional Strength", "Mobility & Posture", "Energy Circuit", "Wellness Mix"],
    "Stress Relief": ["Gentle Hatha Yoga", "Mindful Walk", "Evening Stretch", "Breathwork & Mobility", "Calm Balance", "Restorative Reset"],
}


def build_weekly_schedule(
    daily_exercises: list[dict[str, Any]],
    eligible_pool: list[dict[str, Any]],
    days_per_week: int,
    fitness_goal: str,
    experience_level: str,
    time_budget_min: int,
    variant_seed: int = 0,
) -> list[dict[str, Any]]:
    """Distribute workouts and active recovery days across Monday-Sunday."""
    clamped_days = max(2, min(7, int(days_per_week)))
    active_indices = ACTIVE_DAY_PATTERNS[clamped_days]
    focuses = FOCUS_ROTATIONS.get(fitness_goal, FOCUS_ROTATIONS["General Fitness"])

    # Prepare gentle recovery picks from eligible pool
    recovery_candidates = [
        ex for ex in eligible_pool if ex["category"] in {"Yoga", "Flexibility"}
    ]
    if not recovery_candidates:
        recovery_candidates = eligible_pool[:2] if eligible_pool else daily_exercises[:2]

    # Combine daily picks + remaining eligible picks for varied week
    working_pool: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ex in list(daily_exercises) + list(eligible_pool):
        if ex["name"] not in seen:
            seen.add(ex["name"])
            working_pool.append(ex)

    schedule: list[dict[str, Any]] = []
    active_counter = 0

    for idx, day_name in enumerate(WEEKDAYS):
        if idx in active_indices and working_pool:
            focus = focuses[(active_counter + variant_seed) % len(focuses)]
            # Rotate 2-4 exercises per active day so the week stays fresh
            target_count = 3 if time_budget_min <= 20 else (4 if len(working_pool) >= 4 else len(working_pool))
            if active_counter == 0:
                day_exs = daily_exercises[:target_count]
            else:
                start = (active_counter * 2 + variant_seed) % len(working_pool)
                day_exs = []
                for offset in range(len(working_pool)):
                    if len(day_exs) >= target_count:
                        break
                    candidate = working_pool[(start + offset) % len(working_pool)]
                    if candidate["name"] not in {d["name"] for d in day_exs}:
                        day_exs.append(candidate)

            raw_total = sum(int(e.get("assigned_duration_min", e["duration_min"])) for e in day_exs)
            est_dur = min(time_budget_min, raw_total) if raw_total > 0 else min(time_budget_min, 20)
            ratio = est_dur / max(1, raw_total)
            scaled_ex_durs = [
                max(3, round(int(e.get("assigned_duration_min", e["duration_min"])) * ratio))
                for e in day_exs
            ]
            while scaled_ex_durs and sum(scaled_ex_durs) > est_dur:
                idx_max = max(range(len(scaled_ex_durs)), key=lambda i: scaled_ex_durs[i])
                if scaled_ex_durs[idx_max] <= 1:
                    break
                scaled_ex_durs[idx_max] -= 1
            est_cal = sum(
                max(15, round(int(e.get("assigned_calories", e["calories_per_session"])) * ratio))
                for e in day_exs
            )

            schedule.append(
                {
                    "day": day_name,
                    "short_day": day_name[:3],
                    "is_rest_day": False,
                    "focus": focus,
                    "duration_min": sum(scaled_ex_durs) if scaled_ex_durs else est_dur,
                    "calories": est_cal,
                    "difficulty": experience_level,
                    "exercises": [
                        {
                            "name": e["name"],
                            "category": e["category"],
                            "duration_min": dur,
                            "sets_reps": e["sets_reps"],
                        }
                        for e, dur in zip(day_exs, scaled_ex_durs)
                    ],
                }
            )
            active_counter += 1
        else:
            rec_pick = recovery_candidates[idx % len(recovery_candidates)] if recovery_candidates else None
            schedule.append(
                {
                    "day": day_name,
                    "short_day": day_name[:3],
                    "is_rest_day": True,
                    "focus": "Rest & Active Recovery",
                    "duration_min": 10 if rec_pick else 0,
                    "calories": 35 if rec_pick else 0,
                    "difficulty": "Gentle",
                    "exercises": (
                        [
                            {
                                "name": rec_pick["name"],
                                "category": rec_pick["category"],
                                "duration_min": min(10, rec_pick["duration_min"]),
                                "sets_reps": "Optional light mobility & hydration",
                            }
                        ]
                        if rec_pick
                        else []
                    ),
                }
            )

    return schedule
