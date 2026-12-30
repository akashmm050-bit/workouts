"""Branded PDF (ReportLab) and Excel-friendly CSV exporters for all FitRule AI reports."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

NAVY = colors.HexColor("#0B192C")
NAVY_SOFT = colors.HexColor("#10233D")
GREEN = colors.HexColor("#10B981")
GREEN_DARK = colors.HexColor("#047857")
GREEN_LIGHT = colors.HexColor("#ECFDF5")
AMBER_LIGHT = colors.HexColor("#FFFBEB")
RED_LIGHT = colors.HexColor("#FEF2F2")
MIST = colors.HexColor("#F3F7FA")
BORDER = colors.HexColor("#DCE5EF")
TEXT_DARK = colors.HexColor("#0F172A")
TEXT_MUTED = colors.HexColor("#475569")


def _safe(val: Any) -> str:
    return escape(str(val if val is not None else ""))


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "FitTitle", parent=base["Heading1"], fontSize=18, leading=22,
            textColor=colors.white, spaceAfter=4, fontName="Helvetica-Bold",
        ),
        "subtitle": ParagraphStyle(
            "FitSubtitle", parent=base["Normal"], fontSize=9.5, leading=13,
            textColor=colors.HexColor("#D1FAE5"), spaceAfter=0,
        ),
        "h2": ParagraphStyle(
            "FitH2", parent=base["Heading2"], fontSize=12.5, leading=16,
            textColor=NAVY, spaceBefore=12, spaceAfter=6, fontName="Helvetica-Bold",
        ),
        "body": ParagraphStyle(
            "FitBody", parent=base["Normal"], fontSize=8.6, leading=12,
            textColor=TEXT_DARK, spaceAfter=4,
        ),
        "muted": ParagraphStyle(
            "FitMuted", parent=base["Normal"], fontSize=8, leading=10.5,
            textColor=TEXT_MUTED, spaceAfter=3,
        ),
        "cell": ParagraphStyle(
            "FitCell", parent=base["Normal"], fontSize=7.8, leading=10.2,
            textColor=TEXT_DARK,
        ),
        "cell_bold": ParagraphStyle(
            "FitCellBold", parent=base["Normal"], fontSize=7.8, leading=10.2,
            textColor=NAVY, fontName="Helvetica-Bold",
        ),
        "header_cell": ParagraphStyle(
            "FitHeaderCell", parent=base["Normal"], fontSize=7.9, leading=10,
            textColor=colors.white, fontName="Helvetica-Bold",
        ),
        "kpi_label": ParagraphStyle(
            "FitKpiLabel", parent=base["Normal"], fontSize=7, leading=9,
            textColor=TEXT_MUTED, fontName="Helvetica-Bold",
        ),
        "kpi_value": ParagraphStyle(
            "FitKpiValue", parent=base["Normal"], fontSize=12, leading=15,
            textColor=NAVY, fontName="Helvetica-Bold",
        ),
    }


def _page_footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    w, _h = doc.pagesize
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.6)
    canvas.line(1.4 * cm, 1.25 * cm, w - 1.4 * cm, 1.25 * cm)
    canvas.setFont("Helvetica", 7.3)
    canvas.setFillColor(TEXT_MUTED)
    canvas.drawString(
        1.4 * cm,
        0.82 * cm,
        "FitRule AI — Workout Recommender Using Production Rules | Educational Expert System Report",
    )
    canvas.drawRightString(w - 1.4 * cm, 0.82 * cm, f"Page {doc.page}")
    canvas.restoreState()


def _banner(title: str, subtitle: str, width: float, st: dict[str, ParagraphStyle]) -> Table:
    tbl = Table(
        [
            [Paragraph(_safe(title), st["title"])],
            [Paragraph(_safe(subtitle), st["subtitle"])],
        ],
        colWidths=[width],
    )
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LINEBELOW", (0, -1), (-1, -1), 3, GREEN),
                ("LEFTPADDING", (0, 0), (-1, -1), 16),
                ("RIGHTPADDING", (0, 0), (-1, -1), 16),
                ("TOPPADDING", (0, 0), (0, 0), 13),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 0),
                ("BOTTOMPADDING", (0, 1), (0, 1), 12),
            ]
        )
    )
    return tbl


def _kpi_row(items: list[tuple[str, str]], width: float, st: dict[str, ParagraphStyle]) -> Table:
    col_w = width / max(1, len(items))
    cells = [
        [Paragraph(_safe(label.upper()), st["kpi_label"]), Paragraph(_safe(value), st["kpi_value"])]
        for label, value in items
    ]
    tbl = Table([cells], colWidths=[col_w] * len(items))
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), GREEN_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.7, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return tbl


def _styled_table(
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    st: dict[str, ParagraphStyle],
) -> Table:
    data = [[Paragraph(_safe(h), st["header_cell"]) for h in headers]]
    for r in rows:
        data.append([Paragraph(_safe(c), st["cell"]) for c in r])
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY_SOFT),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, MIST]),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tbl


def _build_pdf(story_fn: Any, is_landscape: bool = False) -> bytes:
    buf = io.BytesIO()
    pagesize = landscape(A4) if is_landscape else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=1.4 * cm,
        rightMargin=1.4 * cm,
        topMargin=1.3 * cm,
        bottomMargin=1.7 * cm,
    )
    usable_w = pagesize[0] - 2.8 * cm
    story = story_fn(usable_w, _styles())
    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return buf.getvalue()


def _csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(headers)
    writer.writerows(rows)
    # UTF-8 with BOM opens cleanly in Microsoft Excel
    return out.getvalue().encode("utf-8-sig")


def _append_plan_sections(
    story: list[Any],
    rec: dict[str, Any],
    w: float,
    st: dict[str, ParagraphStyle],
    heading_prefix: str = "",
) -> None:
    ai = rec.get("ai_analysis") or {}
    facts = rec.get("derived_facts") or {}

    story.append(Spacer(1, 0.35 * cm))
    story.append(
        _kpi_row(
            [
                ("Duration", f"{rec.get('estimated_duration_min', 0)} min"),
                ("Est. Calories", f"{rec.get('estimated_calories', 0)} kcal"),
                ("Difficulty", str(rec.get("difficulty_level", "Beginner"))),
                ("Intensity Cap", str(rec.get("intensity_cap", "Normal"))),
                ("Matched Rules", str(len(rec.get("matched_rules", [])))),
            ],
            w,
            st,
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(_safe(rec.get("plan_summary", "")), st["body"]))

    if ai:
        story.append(Paragraph(f"{heading_prefix}AI Body & Metabolic Analysis", st["h2"]))
        story.append(
            _styled_table(
                ["Metric", "Value", "Metric", "Value"],
                [
                    ["Body Archetype", ai.get("archetype", "—"), "BMI & Category", f"{ai.get('bmi', facts.get('bmi', '—'))} ({ai.get('bmi_category', facts.get('bmi_category', '—'))})"],
                    ["BMR / Est. TDEE", f"{ai.get('bmr_kcal', '—')} / {ai.get('tdee_kcal', '—')} kcal", "Daily Calorie Target", ai.get("daily_calorie_target", "—")],
                    ["Protein Target", ai.get("protein_target", "—"), "Hydration / Sleep", f"{ai.get('hydration_liters', '—')} L | {ai.get('sleep_target', '—')}"],
                    ["Target HR Zone", f"{ai.get('target_hr_zone', '—')} ({ai.get('hr_zone_label', '')})", "Optimal Split", ai.get("recommended_split", "—")],
                ],
                [w * 0.20, w * 0.30, w * 0.20, w * 0.30],
                st,
            )
        )
        if ai.get("body_note"):
            story.append(Spacer(1, 0.15 * cm))
            story.append(Paragraph(f"<b>Body Guidance:</b> {_safe(ai['body_note'])}", st["body"]))

    if rec.get("safety_adjustments"):
        story.append(Paragraph("Safety Rules Enforced", st["h2"]))
        for note in rec["safety_adjustments"]:
            story.append(Paragraph(f"• {_safe(note)}", st["body"]))

    story.append(Paragraph(f"{heading_prefix}Recommended Daily Exercises", st["h2"]))
    ex_rows = [
        [
            ex.get("name", ""),
            ex.get("category", ""),
            f"{ex.get('assigned_duration_min', ex.get('duration_min', 0))} min",
            f"{ex.get('assigned_calories', ex.get('calories_per_session', 0))} kcal",
            ex.get("sets_reps", ""),
            ", ".join(ex.get("matched_rule_codes", [])),
        ]
        for ex in rec.get("exercises", [])
    ]
    story.append(
        _styled_table(
            ["Exercise", "Category", "Time", "Burn", "Prescription", "Rule(s)"],
            ex_rows,
            [w * 0.21, w * 0.14, w * 0.08, w * 0.09, w * 0.34, w * 0.14],
            st,
        )
    )

    story.append(Paragraph(f"{heading_prefix}Matched IF–THEN Production Rules", st["h2"]))
    rule_rows = [
        [
            r.get("rule_code", ""),
            f"P={r.get('priority', 0)} ({r.get('status', '')})",
            r.get("condition_text", ""),
            r.get("action_text", ""),
        ]
        for r in rec.get("matched_rules", [])
    ]
    story.append(
        _styled_table(
            ["Code", "Priority / Status", "IF Condition", "THEN Action"],
            rule_rows,
            [w * 0.08, w * 0.19, w * 0.35, w * 0.38],
            st,
        )
    )

    conflicts = rec.get("conflict_resolution") or []
    story.append(Paragraph(f"{heading_prefix}Conflict Resolution Log", st["h2"]))
    if conflicts:
        c_rows = [
            [c.get("type", ""), f"{c.get('winner', '')} (P={c.get('winner_priority', '')})", c.get("detail", "")]
            for c in conflicts
        ]
        story.append(
            _styled_table(
                ["Conflict Type", "Winning Rule", "Resolution Details"],
                c_rows,
                [w * 0.19, w * 0.18, w * 0.63],
                st,
            )
        )
    else:
        story.append(Paragraph("No rule conflicts occurred — all active rules cooperated harmoniously.", st["muted"]))


# ---------- 1. WORKOUT PLAN ----------
def plan_pdf_bytes(rec: dict[str, Any], user_name: str = "FitRule User", title_override: str | None = None) -> bytes:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    def build(w: float, st: dict[str, ParagraphStyle]) -> list[Any]:
        story: list[Any] = [
            _banner(
                title_override or rec.get("plan_title", "Personalized Workout Plan"),
                f"Prepared for {user_name}  |  Session {rec.get('session_id', 'live')}  |  Generated {stamp}",
                w,
                st,
            )
        ]
        _append_plan_sections(story, rec, w, st)
        if rec.get("weekly_schedule"):
            story.append(Spacer(1, 0.25 * cm))
            story.append(Paragraph("7-Day Weekly Schedule Overview", st["h2"]))
            s_rows = [
                [
                    d.get("day", ""),
                    d.get("focus", ""),
                    f"{d.get('duration_min', 0)} min",
                    f"{d.get('calories', 0)} kcal",
                    ", ".join(e.get("name", "") for e in d.get("exercises", [])),
                ]
                for d in rec["weekly_schedule"]
            ]
            story.append(
                _styled_table(
                    ["Day", "Focus", "Duration", "Burn", "Exercises"],
                    s_rows,
                    [w * 0.13, w * 0.22, w * 0.10, w * 0.09, w * 0.46],
                    st,
                )
            )
        return story

    return _build_pdf(build)


def plan_csv_bytes(rec: dict[str, Any]) -> bytes:
    headers = [
        "Plan Title",
        "Session ID",
        "Exercise",
        "Category",
        "Difficulty",
        "Duration (min)",
        "Est. Calories",
        "Sets & Reps",
        "Location",
        "Equipment",
        "Matched Rules",
        "Rationale",
    ]
    rows = [
        [
            rec.get("plan_title", ""),
            rec.get("session_id", ""),
            ex.get("name", ""),
            ex.get("category", ""),
            ex.get("difficulty", ""),
            ex.get("assigned_duration_min", ex.get("duration_min", 0)),
            ex.get("assigned_calories", ex.get("calories_per_session", 0)),
            ex.get("sets_reps", ""),
            ex.get("location", ""),
            ", ".join(ex.get("equipment_required", [])),
            ", ".join(ex.get("matched_rule_codes", [])),
            ex.get("why_recommended", ""),
        ]
        for ex in rec.get("exercises", [])
    ]
    return _csv_bytes(headers, rows)


# ---------- 2. WEEKLY SCHEDULE ----------
def schedule_pdf_bytes(rec: dict[str, Any], user_name: str = "FitRule User") -> bytes:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    def build(w: float, st: dict[str, ParagraphStyle]) -> list[Any]:
        story: list[Any] = [
            _banner(
                "7-Day Weekly Workout Schedule",
                f"Prepared for {user_name}  |  Plan: {rec.get('plan_title', '')}  |  Generated {stamp}",
                w,
                st,
            ),
            Spacer(1, 0.35 * cm),
        ]
        s_rows = [
            [
                d.get("day", ""),
                "Rest / Recovery" if d.get("is_rest_day") else "Active",
                d.get("focus", ""),
                f"{d.get('duration_min', 0)} min",
                f"{d.get('calories', 0)} kcal",
                "; ".join(f"{e.get('name', '')} ({e.get('duration_min', 0)}m)" for e in d.get("exercises", [])),
            ]
            for d in rec.get("weekly_schedule", [])
        ]
        story.append(
            _styled_table(
                ["Day", "Type", "Focus", "Duration", "Burn", "Exercises"],
                s_rows,
                [w * 0.11, w * 0.12, w * 0.20, w * 0.09, w * 0.09, w * 0.39],
                st,
            )
        )
        return story

    return _build_pdf(build, is_landscape=True)


def schedule_csv_bytes(rec: dict[str, Any]) -> bytes:
    headers = ["Day", "Is Rest Day", "Focus", "Total Duration (min)", "Est. Calories", "Exercise", "Category", "Exercise Duration (min)", "Sets & Reps"]
    rows = []
    for d in rec.get("weekly_schedule", []):
        if d.get("exercises"):
            for e in d["exercises"]:
                rows.append([
                    d.get("day", ""),
                    "Yes" if d.get("is_rest_day") else "No",
                    d.get("focus", ""),
                    d.get("duration_min", 0),
                    d.get("calories", 0),
                    e.get("name", ""),
                    e.get("category", ""),
                    e.get("duration_min", 0),
                    e.get("sets_reps", ""),
                ])
        else:
            rows.append([d.get("day", ""), "Yes", d.get("focus", ""), 0, 0, "Full Rest", "Recovery", 0, "Rest"])
    return _csv_bytes(headers, rows)


# ---------- 3. PROGRESS REPORT ----------
def progress_pdf_bytes(stats: dict[str, Any], user_name: str = "FitRule User") -> bytes:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    def build(w: float, st: dict[str, ParagraphStyle]) -> list[Any]:
        story: list[Any] = [
            _banner(
                "Workout Progress & Consistency Report",
                f"Prepared for {user_name}  |  Generated {stamp}",
                w,
                st,
            ),
            Spacer(1, 0.35 * cm),
            _kpi_row(
                [
                    ("Total Sessions", str(stats.get("total_workouts", 0))),
                    ("Active Minutes", str(stats.get("total_minutes", 0))),
                    ("Calories Burned", f"{stats.get('total_calories', 0)} kcal"),
                    ("Streak", f"{stats.get('streak_days', 0)} days"),
                    ("Weekly Goal", f"{stats.get('weekly_adherence_pct', 0)}%"),
                ],
                w,
                st,
            ),
        ]
        if stats.get("category_counts"):
            story.append(Paragraph("Category Distribution", st["h2"]))
            total = max(1, stats.get("total_workouts", 1))
            c_rows = [
                [cat, str(cnt), f"{round(cnt / total * 100)}%"]
                for cat, cnt in stats["category_counts"].items()
            ]
            story.append(_styled_table(["Category", "Sessions", "Share"], c_rows, [w * 0.55, w * 0.22, w * 0.23], st))

        story.append(Paragraph("Workout Log History", st["h2"]))
        logs = stats.get("logs", [])
        if logs:
            rows = [
                [
                    l.get("workout_date", ""),
                    l.get("exercise_name", ""),
                    l.get("category", ""),
                    f"{l.get('duration_min', 0)} min",
                    f"{l.get('calories_burned', 0)} kcal",
                    l.get("status", ""),
                    l.get("notes", ""),
                ]
                for l in logs
            ]
            story.append(
                _styled_table(
                    ["Date", "Exercise / Session", "Category", "Time", "Burn", "Status", "Notes"],
                    rows,
                    [w * 0.12, w * 0.22, w * 0.14, w * 0.08, w * 0.09, w * 0.10, w * 0.25],
                    st,
                )
            )
        else:
            story.append(Paragraph("No workout sessions logged yet.", st["muted"]))
        return story

    return _build_pdf(build)


def progress_csv_bytes(stats: dict[str, Any]) -> bytes:
    headers = ["Date", "Day", "Exercise / Session", "Category", "Duration (min)", "Calories Burned", "Difficulty", "Status", "Notes"]
    rows = [
        [
            l.get("workout_date", ""),
            l.get("day_of_week", ""),
            l.get("exercise_name", ""),
            l.get("category", ""),
            l.get("duration_min", 0),
            l.get("calories_burned", 0),
            l.get("difficulty_completed", ""),
            l.get("status", ""),
            l.get("notes", ""),
        ]
        for l in stats.get("logs", [])
    ]
    return _csv_bytes(headers, rows)


# ---------- 4. PRODUCTION RULES ----------
def rules_pdf_bytes(rules: list[dict[str, Any]]) -> bytes:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    def build(w: float, st: dict[str, ParagraphStyle]) -> list[Any]:
        story: list[Any] = [
            _banner(
                "Production Rules Knowledge Base Report",
                f"{len(rules)} Declarative IF–THEN Rules  |  Sorted by Priority & Specificity  |  Generated {stamp}",
                w,
                st,
            ),
            Spacer(1, 0.35 * cm),
        ]
        rows = [
            [
                r.get("rule_code", ""),
                r.get("name", ""),
                f"{r.get('rule_type', '')}\nP={r.get('priority', 0)}, S={r.get('specificity', 0)}",
                r.get("condition_text", ""),
                r.get("action_text", ""),
                r.get("explanation", ""),
            ]
            for r in rules
        ]
        story.append(
            _styled_table(
                ["Code", "Rule Name", "Type / Salience", "IF Condition", "THEN Action", "Rationale"],
                rows,
                [w * 0.06, w * 0.14, w * 0.11, w * 0.24, w * 0.23, w * 0.22],
                st,
            )
        )
        return story

    return _build_pdf(build, is_landscape=True)


def rules_csv_bytes(rules: list[dict[str, Any]]) -> bytes:
    headers = ["Rule Code", "Name", "Category", "Rule Type", "Priority", "Specificity", "IF Condition", "THEN Action", "Explanation", "Active"]
    rows = [
        [
            r.get("rule_code", ""),
            r.get("name", ""),
            r.get("category", ""),
            r.get("rule_type", ""),
            r.get("priority", 0),
            r.get("specificity", 0),
            r.get("condition_text", ""),
            r.get("action_text", ""),
            r.get("explanation", ""),
            "Yes" if r.get("is_active", True) else "No",
        ]
        for r in rules
    ]
    return _csv_bytes(headers, rows)


# ---------- 5. EXERCISE LIBRARY ----------
def exercises_pdf_bytes(exercises: list[dict[str, Any]], filter_label: str = "All Categories") -> bytes:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    def build(w: float, st: dict[str, ParagraphStyle]) -> list[Any]:
        story: list[Any] = [
            _banner(
                "Exercise Library Catalog Report",
                f"{len(exercises)} Exercises  |  Filter: {filter_label}  |  Generated {stamp}",
                w,
                st,
            ),
            Spacer(1, 0.35 * cm),
        ]
        rows = [
            [
                e.get("name", ""),
                e.get("category", ""),
                e.get("difficulty", ""),
                f"{e.get('duration_min', 0)}m / ~{e.get('calories_per_session', 0)} kcal",
                e.get("location", ""),
                ", ".join(e.get("equipment_required", [])),
                e.get("target_muscles", ""),
                ", ".join(e.get("contraindications", [])) or "None",
            ]
            for e in exercises
        ]
        story.append(
            _styled_table(
                ["Exercise", "Category", "Level", "Time / Burn", "Location", "Equipment", "Target Muscles", "Avoid With"],
                rows,
                [w * 0.15, w * 0.11, w * 0.08, w * 0.11, w * 0.07, w * 0.12, w * 0.22, w * 0.14],
                st,
            )
        )
        return story

    return _build_pdf(build, is_landscape=True)


def exercises_csv_bytes(exercises: list[dict[str, Any]]) -> bytes:
    headers = [
        "ID", "Name", "Category", "Difficulty", "Duration (min)", "Calories",
        "Sets & Reps", "Rest (s)", "Location", "Equipment", "Target Muscles",
        "Low Impact", "Contraindications", "Safety Notes", "Instructions",
    ]
    rows = [
        [
            e.get("id", ""),
            e.get("name", ""),
            e.get("category", ""),
            e.get("difficulty", ""),
            e.get("duration_min", 0),
            e.get("calories_per_session", 0),
            e.get("sets_reps", ""),
            e.get("rest_seconds", 0),
            e.get("location", ""),
            ", ".join(e.get("equipment_required", [])),
            e.get("target_muscles", ""),
            "Yes" if e.get("is_low_impact") else "No",
            ", ".join(e.get("contraindications", [])) or "None",
            e.get("safety_notes", ""),
            " | ".join(e.get("instructions", [])),
        ]
        for e in exercises
    ]
    return _csv_bytes(headers, rows)


# ---------- 6. FULL EXECUTIVE REPORT ----------
def full_report_pdf_bytes(
    user_name: str,
    profile: dict[str, Any] | None,
    rec: dict[str, Any] | None,
    stats: dict[str, Any],
) -> bytes:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    def build(w: float, st: dict[str, ParagraphStyle]) -> list[Any]:
        story: list[Any] = [
            _banner(
                "FitRule AI — Comprehensive Fitness Report",
                f"Prepared for {user_name}  |  Generated {stamp}  |  Full Profile, AI Plan, Rules & Progress",
                w,
                st,
            ),
            Spacer(1, 0.35 * cm),
        ]
        if profile:
            story.append(Paragraph("1. User Fitness Profile", st["h2"]))
            story.append(
                _styled_table(
                    ["Attribute", "Value", "Attribute", "Value"],
                    [
                        ["Age / Gender", f"{profile['age']} yrs / {profile.get('gender', '—')}", "Weight / Height", f"{profile['weight_kg']} kg / {profile['height_cm']} cm"],
                        ["BMI", f"{profile['bmi']} ({profile['bmi_category']})", "Primary Goal", profile["fitness_goal"]],
                        ["Experience", profile["experience_level"], "Time / Frequency", f"{profile['available_time_min']} min | {profile['days_per_week']} days/wk"],
                        ["Location", profile["workout_location"], "Equipment", ", ".join(profile.get("equipment", ["None"]))],
                        ["Limitations", ", ".join(profile.get("limitations", ["None"])), "Preferences", ", ".join(profile.get("preferences", [])) or "None"],
                    ],
                    [w * 0.20, w * 0.30, w * 0.20, w * 0.30],
                    st,
                )
            )
        if rec:
            _append_plan_sections(story, rec, w, st, heading_prefix="• ")
            if rec.get("weekly_schedule"):
                story.append(PageBreak())
                story.append(Paragraph("Weekly Workout Schedule", st["h2"]))
                s_rows = [
                    [
                        d.get("day", ""),
                        d.get("focus", ""),
                        f"{d.get('duration_min', 0)}m",
                        f"{d.get('calories', 0)} kcal",
                        ", ".join(e.get("name", "") for e in d.get("exercises", [])),
                    ]
                    for d in rec["weekly_schedule"]
                ]
                story.append(
                    _styled_table(
                        ["Day", "Focus", "Time", "Burn", "Exercises"],
                        s_rows,
                        [w * 0.13, w * 0.22, w * 0.08, w * 0.10, w * 0.47],
                        st,
                    )
                )
        story.append(Spacer(1, 0.35 * cm))
        story.append(Paragraph("Progress & Consistency Summary", st["h2"]))
        story.append(
            _kpi_row(
                [
                    ("Total Workouts", str(stats.get("total_workouts", 0))),
                    ("Minutes", str(stats.get("total_minutes", 0))),
                    ("Calories", f"{stats.get('total_calories', 0)} kcal"),
                    ("Streak", f"{stats.get('streak_days', 0)} days"),
                    ("Adherence", f"{stats.get('weekly_adherence_pct', 0)}%"),
                ],
                w,
                st,
            )
        )
        if stats.get("logs"):
            story.append(Spacer(1, 0.2 * cm))
            l_rows = [
                [l.get("workout_date", ""), l.get("exercise_name", ""), l.get("category", ""), f"{l.get('duration_min', 0)}m", f"{l.get('calories_burned', 0)} kcal", l.get("status", "")]
                for l in stats["logs"][:20]
            ]
            story.append(
                _styled_table(
                    ["Date", "Session", "Category", "Time", "Burn", "Status"],
                    l_rows,
                    [w * 0.14, w * 0.32, w * 0.16, w * 0.10, w * 0.12, w * 0.16],
                    st,
                )
            )
        story.append(Spacer(1, 0.3 * cm))
        story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER))
        story.append(Paragraph("Medical Disclaimer: Educational AI expert system output. Consult a qualified physician before beginning intense exercise.", st["muted"]))
        return story

    return _build_pdf(build)
