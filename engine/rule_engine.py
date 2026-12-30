"""Forward-chaining Production Rule Inference Engine with conflict resolution."""

from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from .facts import build_working_memory
from .scheduler import build_weekly_schedule

INTENSITY_RANK = {"Low-Moderate": 1, "Moderate": 2, "Normal": 3}
DIFFICULTY_RANK = {"Beginner": 1, "Intermediate": 2, "Advanced": 3}


def _evaluate_atomic(condition: dict[str, Any], facts: dict[str, Any]) -> bool:
    """Evaluate a single atomic fact predicate against working memory."""
    fact_name = condition.get("fact", "")
    op = condition.get("op", "eq")
    expected = condition.get("value")
    actual = facts.get(fact_name)

    if op == "eq":
        return actual == expected
    if op == "neq":
        return actual != expected
    if op == "in":
        return isinstance(expected, (list, tuple, set)) and actual in expected
    if op == "not_in":
        return isinstance(expected, (list, tuple, set)) and actual not in expected
    if op == "lt":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual < expected
    if op == "lte":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual <= expected
    if op == "gt":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual > expected
    if op == "gte":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual >= expected
    if op == "contains":
        if isinstance(actual, (list, tuple, set)):
            return expected in actual
        if isinstance(actual, str) and isinstance(expected, str):
            return expected.lower() in actual.lower()
        return False
    if op == "not_contains":
        if isinstance(actual, (list, tuple, set)):
            return expected not in actual
        if isinstance(actual, str) and isinstance(expected, str):
            return expected.lower() not in actual.lower()
        return True
    if op == "is_true":
        return bool(actual) is True
    if op == "is_false":
        return bool(actual) is False
    raise ValueError(f"Unsupported rule operator: {op}")


def evaluate_condition(node: dict[str, Any], facts: dict[str, Any]) -> bool:
    """Recursively evaluate a declarative boolean condition AST."""
    if "all" in node:
        return all(evaluate_condition(child, facts) for child in node["all"])
    if "any" in node:
        return any(evaluate_condition(child, facts) for child in node["any"])
    if "not" in node:
        return not evaluate_condition(node["not"], facts)
    return _evaluate_atomic(node, facts)


def _deserialize_exercise(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "slug": row["slug"],
        "category": row["category"],
        "secondary_tags": json.loads(row["secondary_tags_json"]),
        "difficulty": row["difficulty"],
        "duration_min": row["duration_min"],
        "sets_reps": row["sets_reps"],
        "rest_seconds": row["rest_seconds"],
        "calories_per_session": row["calories_per_session"],
        "equipment_required": json.loads(row["equipment_required_json"]),
        "location": row["location"],
        "target_muscles": row["target_muscles"],
        "instructions": json.loads(row["instructions_json"]),
        "safety_notes": row["safety_notes"],
        "contraindications": json.loads(row["contraindications_json"]),
        "image_url": row["image_url"],
        "is_low_impact": bool(row["is_low_impact"]),
        "is_short_friendly": bool(row["is_short_friendly"]),
    }


def _deserialize_rule(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "rule_code": row["rule_code"],
        "name": row["name"],
        "category": row["category"],
        "priority": row["priority"],
        "specificity": row["specificity"],
        "rule_type": row["rule_type"],
        "condition": json.loads(row["condition_json"]),
        "condition_text": row["condition_text"],
        "action": json.loads(row["action_json"]),
        "action_text": row["action_text"],
        "explanation": row["explanation"],
        "is_active": bool(row["is_active"]),
    }


class InferenceEngine:
    """Database-driven forward-chaining workout expert system."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def load_rules(self, active_only: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM Production_Rules"
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY priority DESC, specificity DESC, rule_code ASC"
        rows = self.conn.execute(query).fetchall()
        return [_deserialize_rule(r) for r in rows]

    def load_exercises(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM Workout_Exercises ORDER BY category, difficulty, name"
        ).fetchall()
        return [_deserialize_exercise(r) for r in rows]

    def recommend(self, profile: dict[str, Any], variant_seed: int = 0) -> dict[str, Any]:
        """Run full match -> conflict resolve -> select -> schedule inference cycle."""
        facts = build_working_memory(profile)
        rules = self.load_rules(active_only=True)
        exercises = self.load_exercises()
        exercise_by_name = {ex["name"]: ex for ex in exercises}

        # 1. MATCH PHASE: Identify all satisfied IF-THEN rules
        matched_non_fallback: list[dict[str, Any]] = []
        fallback_rule: dict[str, Any] | None = None

        for rule in rules:
            if rule["rule_type"] == "FALLBACK":
                fallback_rule = rule
                continue
            if evaluate_condition(rule["condition"], facts):
                matched_non_fallback.append(rule)

        # Sort conflict set by salience: (priority DESC, specificity DESC, rule_code ASC)
        matched_non_fallback.sort(
            key=lambda r: (-r["priority"], -r["specificity"], r["rule_code"])
        )

        primary_rules = [r for r in matched_non_fallback if r["rule_type"] == "RECOMMEND"]
        safety_rules = [r for r in matched_non_fallback if r["rule_type"] == "SAFETY"]
        constraint_rules = [r for r in matched_non_fallback if r["rule_type"] == "CONSTRAINT"]
        modifier_rules = [r for r in matched_non_fallback if r["rule_type"] == "MODIFY"]

        fallback_used = False
        if not primary_rules:
            fallback_used = True
            if fallback_rule is not None:
                primary_rules = [fallback_rule]
                matched_non_fallback.append(fallback_rule)

        # 2. CONFLICT RESOLUTION & CONSTRAINT AGGREGATION
        excluded_names: dict[str, dict[str, Any]] = {}  # exercise_name -> winning rule
        excluded_contraindications: dict[str, dict[str, Any]] = {}
        boosted_by: dict[str, list[dict[str, Any]]] = {}
        proposed_by: dict[str, list[dict[str, Any]]] = {}

        bodyweight_only = False
        home_compatible_only = False
        low_impact_only = False
        short_friendly_only = False
        limit_cardio = False
        include_cooldown = False

        max_duration_min = int(facts["available_time_min"])
        min_exercises = 3 if max_duration_min <= 20 else 4
        max_exercises = 4 if max_duration_min <= 20 else (5 if max_duration_min < 50 else 6)
        intensity_cap = "Normal"
        intensity_cap_rule: dict[str, Any] | None = None

        safety_adjustments: list[str] = []
        rule_tips: list[str] = []
        conflict_log: list[dict[str, Any]] = []
        primary_categories: list[str] = []

        # Collect recommendations from RECOMMEND/FALLBACK rules (already priority sorted)
        for rule in primary_rules:
            action = rule["action"]
            for cat in action.get("primary_categories", []):
                if cat not in primary_categories:
                    primary_categories.append(cat)
            for ex_name in action.get("recommend_exercises", []):
                proposed_by.setdefault(ex_name, []).append(rule)
            if action.get("tip"):
                rule_tips.append(f"[{rule['rule_code']}] {action['tip']}")

        # Record conflict resolution if multiple RECOMMEND rules matched
        if len(primary_rules) > 1:
            anchor = primary_rules[0]
            secondary_codes = [f"{r['rule_code']} (P={r['priority']})" for r in primary_rules[1:]]
            conflict_log.append(
                {
                    "type": "PRIORITY_RANKING",
                    "winner": anchor["rule_code"],
                    "winner_priority": anchor["priority"],
                    "overridden": [r["rule_code"] for r in primary_rules[1:]],
                    "detail": (
                        f"Multiple goal rules matched. {anchor['rule_code']} ({anchor['name']}, "
                        f"Priority {anchor['priority']}, Specificity {anchor['specificity']}) "
                        f"selected as primary plan anchor over {', '.join(secondary_codes)}, "
                        "which contributed secondary exercise diversity."
                    ),
                }
            )

        # Apply SAFETY, CONSTRAINT, and MODIFY rules in strict salience order
        for rule in safety_rules + constraint_rules + modifier_rules:
            action = rule["action"]
            if action.get("tip"):
                if rule["rule_type"] == "SAFETY":
                    safety_adjustments.append(f"[{rule['rule_code']}] {action['tip']}")
                else:
                    rule_tips.append(f"[{rule['rule_code']}] {action['tip']}")

            for contra in ([action["exclude_contraindication"]] if action.get("exclude_contraindication") else []):
                excluded_contraindications.setdefault(contra, rule)

            for ex_name in action.get("exclude_exercises", []):
                if ex_name not in excluded_names:
                    excluded_names[ex_name] = rule

            for ex_name in action.get("boost_exercises", []):
                boosted_by.setdefault(ex_name, []).append(rule)

            if action.get("bodyweight_only"):
                bodyweight_only = True
            if action.get("home_compatible_only"):
                home_compatible_only = True
            if action.get("low_impact_only"):
                low_impact_only = True
            if action.get("short_friendly_only"):
                short_friendly_only = True
            if action.get("limit_cardio"):
                limit_cardio = True
            if action.get("include_cooldown"):
                include_cooldown = True

            if "max_duration_min" in action:
                new_cap = int(action["max_duration_min"])
                if new_cap < max_duration_min:
                    max_duration_min = new_cap
                else:
                    conflict_log.append(
                        {
                            "type": "TIME_CAP",
                            "winner": rule["rule_code"],
                            "winner_priority": rule["priority"],
                            "overridden": [p["rule_code"] for p in primary_rules],
                            "detail": (
                                f"{rule['rule_code']} ({rule['name']}, P={rule['priority']}) "
                                f"enforced Express format capping session to <= {new_cap} min "
                                f"(user time budget: {facts['available_time_min']} min)."
                            ),
                        }
                    )
            if "max_exercises" in action:
                max_exercises = min(max_exercises, int(action["max_exercises"]))
            if "min_exercises" in action:
                min_exercises = max(min_exercises, int(action["min_exercises"]))
            if min_exercises > max_exercises:
                min_exercises = max_exercises

            new_cap_label = action.get("intensity_cap")
            if new_cap_label and INTENSITY_RANK[new_cap_label] < INTENSITY_RANK[intensity_cap]:
                old_cap = intensity_cap
                intensity_cap = new_cap_label
                intensity_cap_rule = rule
                conflict_log.append(
                    {
                        "type": "INTENSITY_CAP",
                        "winner": rule["rule_code"],
                        "winner_priority": rule["priority"],
                        "overridden": [p["rule_code"] for p in primary_rules],
                        "detail": (
                            f"{rule['rule_code']} ({rule['name']}, P={rule['priority']}) "
                            f"lowered intensity ceiling from {old_cap} to {intensity_cap}."
                        ),
                    }
                )

        # Explicitly log every exercise conflict where a higher-priority rule overrode a proposal
        removed_by_rule: dict[tuple[str, str], list[str]] = {}
        for ex_name, proposing_rules in proposed_by.items():
            ex = exercise_by_name.get(ex_name)
            if not ex:
                continue
            blocker = self._find_blocking_rule(
                ex,
                facts,
                excluded_names,
                excluded_contraindications,
                low_impact_only,
                bodyweight_only,
                safety_rules,
                constraint_rules,
                modifier_rules,
            )
            if blocker is not None:
                for p_rule in proposing_rules:
                    key = (blocker["rule_code"], p_rule["rule_code"])
                    removed_by_rule.setdefault(key, []).append(ex_name)

        for (winner_code, loser_code), affected in removed_by_rule.items():
            winner = next(r for r in matched_non_fallback if r["rule_code"] == winner_code)
            loser = next(r for r in matched_non_fallback if r["rule_code"] == loser_code)
            conflict_log.append(
                {
                    "type": "RULE_OVERRIDE",
                    "winner": winner_code,
                    "winner_priority": winner["priority"],
                    "overridden": [loser_code],
                    "exercises_removed": affected,
                    "detail": (
                        f"{winner_code} ({winner['name']}, Priority {winner['priority']}) "
                        f"OVERRODE {loser_code} ({loser['name']}, Priority {loser['priority']}) — "
                        f"removed {', '.join(affected)}."
                    ),
                }
            )

        # 3. ELIGIBILITY FILTERING
        user_equipment = set(facts["equipment"])
        user_limitations = {lim for lim in facts["limitations"] if lim != "None"}
        user_diff_rank = DIFFICULTY_RANK.get(facts["experience_level"], 1)
        if intensity_cap == "Low-Moderate":
            user_diff_rank = 1
        elif intensity_cap == "Moderate":
            user_diff_rank = min(user_diff_rank, 2)

        def is_eligible(ex: dict[str, Any], allow_harder: bool = False) -> bool:
            if ex["name"] in excluded_names:
                return False
            if user_limitations & set(ex["contraindications"]):
                return False
            if low_impact_only and not ex["is_low_impact"]:
                return False
            if (home_compatible_only or facts["workout_location"] == "Home") and ex["location"] == "Gym":
                return False
            req_eq = [e for e in ex["equipment_required"] if e != "None"]
            if bodyweight_only and req_eq:
                return False
            if req_eq and not set(req_eq).issubset(user_equipment):
                return False
            if not allow_harder and DIFFICULTY_RANK.get(ex["difficulty"], 1) > user_diff_rank + 1:
                return False
            return True

        eligible_exercises = [ex for ex in exercises if is_eligible(ex)]
        if len(eligible_exercises) < 3:
            # Relax non-safety difficulty margin if tight constraints narrow pool
            eligible_exercises = [ex for ex in exercises if is_eligible(ex, allow_harder=True)]

        # 4. RANKING & SELECTION (with deterministic regeneration rotation)
        ranked_pool: list[tuple[tuple[Any, ...], dict[str, Any], list[dict[str, Any]]]] = []
        primary_cat_set = set(primary_categories)

        for ex in eligible_exercises:
            ex_rules: list[dict[str, Any]] = []
            score = 0

            for r in boosted_by.get(ex["name"], []):
                ex_rules.append(r)
                score += 65 if r["rule_type"] == "SAFETY" else 42

            for r in proposed_by.get(ex["name"], []):
                if r not in ex_rules:
                    ex_rules.append(r)
                score += r["priority"]

            if ex["category"] in primary_cat_set:
                score += 20
            if short_friendly_only and ex["is_short_friendly"]:
                score += 12
            if limit_cardio and ex["category"] == "Cardio" and facts["fitness_goal"] == "Muscle Gain":
                score -= 25
            if DIFFICULTY_RANK.get(ex["difficulty"], 1) == user_diff_rank:
                score += 10
            elif DIFFICULTY_RANK.get(ex["difficulty"], 1) > user_diff_rank:
                score -= 12

            # High-preference synergy bonus
            prefs = set(facts["preferences"])
            if "Calm & Mindful" in prefs and ex["category"] in {"Yoga", "Flexibility"}:
                score += 15
            if "Outdoor" in prefs and "outdoor" in ex["secondary_tags"]:
                score += 15
            if "High Energy" in prefs and "high-energy" in ex["secondary_tags"]:
                score += 12

            if ex_rules:
                # Stable boost + tie-breaking
                sort_key = (-score, ex["name"])
            else:
                # Secondary backup candidates still safe for regeneration & variety
                sort_key = (-(score - 40), ex["name"])

            ranked_pool.append((sort_key, ex, ex_rules))

        ranked_pool.sort(key=lambda item: item[0])

        # Apply deterministic rotation when user clicks "Regenerate"
        if variant_seed > 0 and len(ranked_pool) > max_exercises:
            # Keep top 1 highest-safety/core anchor if safety-boosted, rotate remainder
            top_tier = [item for item in ranked_pool if item[0][0] <= -60]
            rest_tier = [item for item in ranked_pool if item[0][0] > -60]
            if len(top_tier) >= 2:
                shift = variant_seed % len(top_tier)
                top_tier = top_tier[shift:] + top_tier[:shift]
            if rest_tier:
                r_shift = variant_seed % len(rest_tier)
                rest_tier = rest_tier[r_shift:] + rest_tier[:r_shift]
            ranked_pool = top_tier + rest_tier

        # Determine balanced target exercise count respecting both time budget and rule constraints
        if max_duration_min <= 20:
            target_ex_count = min(max_exercises, max(min_exercises, 3))
        elif max_duration_min >= 50 and include_cooldown:
            target_ex_count = max(min_exercises, min(max_exercises, 6))
        else:
            target_ex_count = max(min_exercises, min(max_exercises, 5))

        picked_entries: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
        used_names: set[str] = set()

        for _key, ex, ex_rules in ranked_pool:
            if len(picked_entries) >= target_ex_count:
                break
            if ex["name"] in used_names:
                continue
            if ex["category"] == "Cardio" and limit_cardio:
                existing_cardio = sum(1 for item, _ in picked_entries if item["category"] == "Cardio")
                if existing_cardio >= 1:
                    continue
            picked_entries.append((ex, ex_rules))
            used_names.add(ex["name"])

        # Ensure extended sessions finish with a cool-down when possible
        if include_cooldown and all(item["category"] not in {"Flexibility", "Yoga"} for item, _ in picked_entries):
            for _key, ex, ex_rules in ranked_pool:
                if ex["category"] in {"Flexibility", "Yoga"} and ex["name"] not in used_names:
                    if len(picked_entries) >= max_exercises and len(picked_entries) > 1:
                        picked_entries.pop()
                    picked_entries.append((ex, [*ex_rules, {"rule_code": "R26", "name": "Extended Full-Session Builder", "priority": 64}]))
                    used_names.add(ex["name"])
                    break

        # Allocate integer durations guaranteeing total <= max_duration_min (never overflows!)
        selected_items: list[dict[str, Any]] = []
        total_duration = 0

        if picked_entries:
            raw_durs = [max(1, int(ex["duration_min"])) for ex, _ in picked_entries]
            raw_sum = sum(raw_durs)
            if raw_sum <= max_duration_min:
                allocated_durs = raw_durs[:]
            else:
                # Proportional scaling with floor guarantee and strict sum <= max_duration_min
                min_floor = min(4, max(1, max_duration_min // len(picked_entries)))
                scaled_float = [d * (max_duration_min / raw_sum) for d in raw_durs]
                allocated_durs = [max(min_floor, int(val)) for val in scaled_float]
                # Trim 1 min at a time from largest items until sum <= max_duration_min
                while sum(allocated_durs) > max_duration_min:
                    idx_max = max(range(len(allocated_durs)), key=lambda i: allocated_durs[i])
                    if allocated_durs[idx_max] <= 1:
                        break
                    allocated_durs[idx_max] -= 1
                # Distribute leftover integer minutes to items with largest fractional remainder
                leftover = max_duration_min - sum(allocated_durs)
                remainders = sorted(
                    range(len(picked_entries)),
                    key=lambda i: -(scaled_float[i] - int(scaled_float[i])),
                )
                for i in remainders:
                    if leftover <= 0:
                        break
                    if allocated_durs[i] < raw_durs[i]:
                        allocated_durs[i] += 1
                        leftover -= 1

            for (ex, ex_rules), assigned_duration in zip(picked_entries, allocated_durs):
                orig_dur = max(1, int(ex["duration_min"]))
                time_note = ""
                if assigned_duration < orig_dur:
                    time_note = f"Compact time scaling applied: {orig_dur} min → {assigned_duration} min to fit your {max_duration_min} min session."
                duration_ratio = assigned_duration / orig_dur
                assigned_calories = max(15, round(int(ex["calories_per_session"]) * duration_ratio))

                rule_codes = sorted({r["rule_code"] for r in ex_rules})
                if not rule_codes:
                    anchor = primary_rules[0]
                    rule_codes = [anchor["rule_code"]]
                    why = f"Selected as a safe {ex['category'].lower()} complement matching your {facts['workout_location']} setup and {facts['experience_level']} level."
                else:
                    rule_summary = ", ".join(
                        f"{r['rule_code']} ({r['name']})" for r in sorted(ex_rules, key=lambda x: -x["priority"])[:2]
                    )
                    why = f"Recommended by {rule_summary}."
                if time_note:
                    why = f"{why} {time_note}"

                selected_items.append(
                    {
                        **ex,
                        "assigned_duration_min": assigned_duration,
                        "assigned_calories": assigned_calories,
                        "matched_rule_codes": rule_codes,
                        "why_recommended": why,
                        "time_adjusted": bool(time_note),
                    }
                )
                total_duration += assigned_duration

        # Final hard safety guarantee for R99 fallback if pool was ultra-restricted
        if not selected_items:
            fallback_used = True
            for safe_name in ["Brisk Walking", "Bodyweight Squats", "Bird-Dog Core Stability", "Full-Body Stretching Flow"]:
                ex = exercise_by_name.get(safe_name)
                if ex and not (user_limitations & set(ex["contraindications"])):
                    dur = min(ex["duration_min"], max(5, max_duration_min // 3))
                    selected_items.append(
                        {
                            **ex,
                            "assigned_duration_min": dur,
                            "assigned_calories": max(15, round(ex["calories_per_session"] * (dur / ex["duration_min"]))),
                            "matched_rule_codes": ["R99"],
                            "why_recommended": "Added by R99 (Balanced Wellness Fallback) to guarantee a safe executable plan.",
                            "time_adjusted": dur < ex["duration_min"],
                        }
                    )
                    total_duration += dur

        total_calories = sum(item["assigned_calories"] for item in selected_items)

        # Anchor plan title and summary from winning primary rule
        anchor_rule = primary_rules[0]
        base_title = anchor_rule["action"].get("plan_title", f"{facts['fitness_goal']} Personalized Plan")
        if variant_seed > 0:
            plan_title = f"{base_title} · Variation #{variant_seed + 1}"
        else:
            plan_title = base_title

        summary_parts = [
            f"Generated by {len(matched_non_fallback)} active production rule(s)",
            f"primary anchor {anchor_rule['rule_code']} (Priority {anchor_rule['priority']})",
        ]
        if max_duration_min <= 20:
            summary_parts.append("compacted to Express format (≤ 20 min)")
        if safety_rules:
            summary_parts.append(f"{len(safety_rules)} safety rule(s) enforced")
        if fallback_used:
            summary_parts.append("fallback rule R99 activated")
        plan_summary = "; ".join(summary_parts).capitalize() + "."

        # Build transparent matched rule trace
        matched_trace: list[dict[str, Any]] = []
        for idx, rule in enumerate(matched_non_fallback):
            status = "ACTIVE"
            if rule["rule_type"] == "FALLBACK":
                status = "FALLBACK_ACTIVE"
            elif rule["rule_type"] == "SAFETY":
                status = "SAFETY_ENFORCED"
            elif rule["rule_type"] == "RECOMMEND":
                status = "PRIMARY_ANCHOR" if idx == 0 or rule["rule_code"] == anchor_rule["rule_code"] else "SECONDARY_GOAL"
            elif rule["rule_type"] == "CONSTRAINT":
                status = "CONSTRAINT_APPLIED"
            elif rule["rule_type"] == "MODIFY":
                status = "MODIFIER_APPLIED"

            matched_trace.append(
                {
                    "rule_code": rule["rule_code"],
                    "name": rule["name"],
                    "category": rule["category"],
                    "rule_type": rule["rule_type"],
                    "priority": rule["priority"],
                    "specificity": rule["specificity"],
                    "condition_text": rule["condition_text"],
                    "action_text": rule["action_text"],
                    "explanation": rule["explanation"],
                    "status": status,
                }
            )

        # Build 7-day weekly workout schedule from safe eligible pool
        weekly_schedule = build_weekly_schedule(
            daily_exercises=selected_items,
            eligible_pool=[ex for _k, ex, _r in ranked_pool],
            days_per_week=facts["days_per_week"],
            fitness_goal=facts["fitness_goal"],
            experience_level=facts["experience_level"],
            time_budget_min=max_duration_min,
            variant_seed=variant_seed,
        )

        effective_difficulty = (
            "Beginner"
            if intensity_cap == "Low-Moderate"
            else ("Intermediate" if intensity_cap == "Moderate" and facts["experience_level"] == "Advanced" else facts["experience_level"])
        )

        return {
            "session_id": uuid.uuid4().hex[:12],
            "variant_seed": variant_seed,
            "plan_title": plan_title,
            "plan_summary": plan_summary,
            "estimated_duration_min": total_duration,
            "estimated_calories": total_calories,
            "difficulty_level": effective_difficulty,
            "intensity_cap": intensity_cap,
            "intensity_cap_rule": intensity_cap_rule["rule_code"] if intensity_cap_rule else None,
            "input_snapshot": profile,
            "derived_facts": facts,
            "matched_rules": matched_trace,
            "conflict_resolution": conflict_log,
            "exercises": selected_items,
            "weekly_schedule": weekly_schedule,
            "safety_adjustments": safety_adjustments,
            "rule_tips": rule_tips,
            "fallback_used": fallback_used,
            "total_rules_evaluated": len(rules),
            "total_rules_matched": len(matched_trace),
        }

    def _find_blocking_rule(
        self,
        ex: dict[str, Any],
        facts: dict[str, Any],
        excluded_names: dict[str, dict[str, Any]],
        excluded_contraindications: dict[str, dict[str, Any]],
        low_impact_only: bool,
        bodyweight_only: bool,
        safety_rules: list[dict[str, Any]],
        constraint_rules: list[dict[str, Any]],
        modifier_rules: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        if ex["name"] in excluded_names:
            return excluded_names[ex["name"]]
        for contra in ex["contraindications"]:
            if contra in excluded_contraindications:
                return excluded_contraindications[contra]
        if low_impact_only and not ex["is_low_impact"]:
            for r in safety_rules + modifier_rules:
                if r["action"].get("low_impact_only"):
                    return r
        req_eq = [e for e in ex["equipment_required"] if e != "None"]
        if bodyweight_only and req_eq:
            for r in constraint_rules + safety_rules:
                if r["action"].get("bodyweight_only"):
                    return r
        if facts["workout_location"] == "Home" and ex["location"] == "Gym":
            for r in constraint_rules:
                if r["action"].get("home_compatible_only"):
                    return r
        return None
