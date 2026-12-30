# Project Documentation: Workout Recommender Using Production Rules

**Project Title:** FitRule AI — Workout Recommender Using Production Rules  
**Domain:** Artificial Intelligence / Rule-Based Expert System & Full-Stack Web Development  
**Technology Stack:** HTML5, CSS3, JavaScript, Python Flask, SQLite  

---

## 1. Project Introduction

Physical fitness planning requires balancing multiple interacting factors: a person's age, weight, height (and derived Body Mass Index), experience level, primary goal, available time, training location, equipment access, and physical limitations. **FitRule AI** applies classical Artificial Intelligence — specifically a **Production Rule-Based Expert System** — to deliver personalized, safe, and fully explainable workout recommendations through a modern web interface.

Unlike black-box models or hardcoded template pickers, FitRule AI stores **31 declarative IF–THEN production rules** inside a relational SQLite database (`Production_Rules`) and executes a genuine **forward-chaining inference engine** (`engine/rule_engine.py`). Every recommendation clearly shows which rules matched, why conflicts were resolved in a specific order, and how exercises were adjusted for safety or session duration.

---

## 2. Problem Statement

Most entry-level fitness applications suffer from three critical limitations:

1. **One-Size-Fits-All Plans:** Beginners with injuries, seniors, or users with zero equipment and 15–20 minute windows receive impractical or unsafe routines.
2. **Lack of Conflict Handling:** Combining competing requirements (e.g., *Weight Loss* + *Knee Pain*, or *Muscle Gain* + *≤ 20 minutes* + *Home/No Equipment*) often produces contradictory advice.
3. **Zero Explainability:** Users are shown exercises without learning *why* specific movements were chosen or excluded, eroding trust and educational value.

FitRule AI solves these issues through formal IF–THEN reasoning, explicit priority-based conflict resolution, and transparent explanation traces.

---

## 3. Objectives

- Build an authentic **rule-based inference engine** capable of evaluating nested boolean AST conditions (`all`, `any`, `not`) against enriched working memory facts.
- Author **at least 20** (delivered **31**) meaningful IF–THEN production rules covering goals, experience levels, biometrics (BMI), age brackets, location, equipment, time budgets, preferences, injury safety, and fallback handling.
- Implement **conflict resolution** using salience ordering `(priority DESC, specificity DESC, rule_code ASC)` so safety constraints always override aggressive workout rules.
- Support **graceful fallback** (`R99`) when no exact goal rule matches.
- Deliver a complete, responsive **Flask + SQLite** web application featuring user authentication, fitness profiling, daily plans, 7-day weekly scheduling, regeneration variety, exercise library (**43 exercises across 6 categories**), live What-If simulator, and workout progress tracking.

---

## 4. Existing System vs Proposed System

| Feature | Existing Static / Generic Apps | Proposed FitRule AI Expert System |
| --- | --- | --- |
| Reasoning Mechanism | Hardcoded plans or opaque score weights | Forward-chaining IF–THEN AST production rules loaded from SQLite |
| Conflict Resolution | Rarely handled or manual user filtering | Formal salience resolution (`priority`, `specificity`) with logged overrides |
| Safety Handling | Generic disclaimer text | Active high-priority safety rules (`R19–R24`, P=92–98) removing contraindicated exercises |
| Explainability | Absent | Displays rule code, IF/THEN clauses, priority, rationale, and conflict log |
| Fallback Behavior | Empty results or generic error | Automatic `R99` Balanced Safe Wellness Fallback |
| Biometric Adaptation | Ignored after profile creation | Derives BMI, BMI category, age group, BMR, and time tier automatically |
| Variety | Repeats the same static routine | Deterministic `variant_seed` regeneration honoring all active constraints |

---

## 5. System Architecture

```mermaid
flowchart LR
    subgraph Client ["Presentation Layer (Browser)"]
        UI["HTML5 / CSS3 / Vanilla JS<br/>Navy, White & Green UI"]
    end

    subgraph Server ["Application Layer (Python Flask)"]
        Auth["Auth Blueprint<br/>(/register, /login, /logout)"]
        Pages["Page Blueprint<br/>(Dashboard, Profile, Plan, Schedule, Rules, Docs)"]
        API["REST API Blueprint<br/>(/api/*)"]
    end

    subgraph AI ["AI Expert System Layer"]
        WM["Working Memory Builder<br/>engine/facts.py"]
        IE["Forward-Chaining Engine<br/>engine/rule_engine.py"]
        SCH["Weekly Scheduler<br/>engine/scheduler.py"]
    end

    subgraph DB ["Data Layer (SQLite 3)"]
        SQL["Users · Fitness_Profile · Workout_Exercises<br/>Production_Rules · Workout_Recommendations · Workout_Progress"]
    end

    UI <--> Auth
    UI <--> Pages
    UI <--> API
    API --> WM
    Pages --> WM
    WM --> IE
    IE --> SCH
    Auth <--> SQL
    Pages <--> SQL
    API <--> SQL
    IE <--> SQL
```

---

## 6. Use Case Diagram

```mermaid
flowchart LR
    Guest(["Visitor / Guest"])
    User(["Registered User"])

    Guest --> UC1["Explore Homepage & Categories"]
    Guest --> UC2["Browse & Filter Exercise Library"]
    Guest --> UC3["Inspect Rules & Live Simulator"]
    Guest --> UC4["Register / Log In"]

    User --> UC5["Manage Fitness Profile (Live BMI)"]
    User --> UC6["Generate Personalized Workout Plan"]
    User --> UC7["Inspect Matched Rules & Conflict Log"]
    User --> UC8["Regenerate Plan Variations"]
    User --> UC9["View & Complete Weekly Schedule"]
    User --> UC10["Log Progress, Streaks & View Analytics"]
    User --> UC11["Read Project Documentation"]
```

---

## 7. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    Users ||--o| Fitness_Profile : "maintains"
    Users ||--o{ Workout_Recommendations : "receives"
    Users ||--o{ Workout_Progress : "logs"
    Workout_Recommendations ||--o{ Workout_Progress : "tracks"
    Workout_Exercises ||--o{ Workout_Progress : "referenced_by"

    Users {
        int id PK
        string full_name
        string email UK
        string password_hash
        string role
        datetime created_at
    }
    Fitness_Profile {
        int id PK
        int user_id FK
        int age
        string gender
        float weight_kg
        float height_cm
        float bmi
        string bmi_category
        string fitness_goal
        string experience_level
        int available_time_min
        string workout_location
        json equipment_json
        json limitations_json
        json preferences_json
        int days_per_week
    }
    Workout_Exercises {
        int id PK
        string name UK
        string slug UK
        string category
        string difficulty
        int duration_min
        string sets_reps
        int calories_per_session
        json equipment_required_json
        string location
        json instructions_json
        json contraindications_json
        int is_low_impact
    }
    Production_Rules {
        int id PK
        string rule_code UK
        string name
        string category
        int priority
        int specificity
        string rule_type
        json condition_json
        string condition_text
        json action_json
        string action_text
        string explanation
        int is_active
    }
    Workout_Recommendations {
        int id PK
        int user_id FK
        string session_id
        int variant_seed
        string plan_title
        int estimated_duration_min
        int estimated_calories
        string intensity_cap
        json matched_rules_json
        json conflict_resolution_json
        json exercises_json
        json weekly_schedule_json
        int fallback_used
    }
    Workout_Progress {
        int id PK
        int user_id FK
        int recommendation_id FK
        int exercise_id FK
        string exercise_name
        string category
        date workout_date
        int duration_min
        int calories_burned
        string status
    }
```

---

## 8. Production Rule Engine Flowchart

```mermaid
flowchart TD
    A["Receive User Profile Input"] --> B["Validate & Sanitize Input<br/>(age, weight, height, goal, etc.)"]
    B --> C["Build Working Memory<br/>Derive BMI, BMI Category, Age Group, BMR, Time Tier"]
    C --> D["Load Active Rules from Production_Rules<br/>& Exercises from Workout_Exercises"]
    D --> E["Match Phase: Recursively Evaluate<br/>condition_json AST against Facts"]
    E --> F{"Any Primary<br/>RECOMMEND Rule Matched?"}
    F -- No --> G["Activate Fallback Rule R99<br/>(fallback_used = True)"]
    F -- Yes --> H["Form Conflict Set (Agenda)<br/>Sort by (priority DESC, specificity DESC)"]
    G --> H
    H --> I["Apply SAFETY (P=92-98), CONSTRAINT & MODIFY Rules<br/>Record Overrides & Intensity Caps"]
    I --> J["Eligibility Filter:<br/>Location, Equipment, Contraindications, Low-Impact"]
    J --> K["Score, Rotate (variant_seed),<br/>& Proportionally Scale Durations (<= budget)"]
    K --> L["Build 7-Day Weekly Schedule<br/>& Attach Rule Attributions"]
    L --> M["Persist to Workout_Recommendations<br/>& Render Explainable Plan"]
```

---

## 9. Explanation of IF–THEN Production Rules

Every rule stored in `Production_Rules` is represented as a **declarative JSON Abstract Syntax Tree (AST)** paired with human-readable text:

```json
{
  "all": [
    {"fact": "fitness_goal", "op": "eq", "value": "Weight Loss"},
    {"fact": "experience_level", "op": "eq", "value": "Beginner"}
  ]
}
```

### Priority Tiers (Conflict Resolution Strategy)
1. **Safety Rules (`SAFETY`, Priority 92–98):** `R19` (Senior Beginner), `R20` (Knee Pain), `R21` (Back Pain), `R22` (Shoulder Injury), `R23` (High Blood Pressure / Asthma), `R24` (Wrist Pain). Highest precedence — strictly override conflicting goal recommendations.
2. **Primary Goal Rules (`RECOMMEND`, Priority 78–88):** `R01–R03`, `R05`, `R07–R14`, `R29–R30`. Determine plan title anchor, target categories, and core exercises.
3. **Biometric & Constraint Modifiers (`MODIFY` / `CONSTRAINT`, Priority 62–77):** `R04` (Home Zero-Equipment), `R06` (Express `<= 20 min`), `R15–R18` (Machines, Bands, High/Low BMI), `R25–R28` (45+ warm-up, Extended 50+ min cool-down, Low-Impact preference, Home Dumbbells).
4. **Fallback Rule (`FALLBACK`, Priority 10):** `R99` guarantees a safe balanced routine if no primary `RECOMMEND` rule fires.

---

## 10. Implementation Details

- **Database Management (`database/db.py`, `database/schema.sql`, `database/seed.py`)**: Uses WAL mode, `PRAGMA foreign_keys = ON`, parameterized queries throughout (preventing SQL injection), `CHECK` constraints, indexes on hot columns, and idempotent seeding (`ON CONFLICT DO NOTHING`).
- **Authentication & Security (`routes/auth_routes.py`, `config.py`)**: Uses Werkzeug salted password hashing, auto-generated persistent secret key (`instance/.secret_key`), HTTP-only `Lax` session cookies, safe redirect validation, and user-ownership verification on every progress/recommendation endpoint.
- **Deterministic Duration Allocation (`engine/rule_engine.py`)**: Scales exercise durations proportionally with floor protection and remainder redistribution so total prescribed duration **never overflows** the user's `available_time_min` budget (strictly enforced for Express `<= 20 min` sessions).
- **Frontend UI (`static/css/`, `static/js/`, `templates/`)**: Built with a dark-navy (`#0B192C`), crisp white (`#FFFFFF`), and vibrant emerald-green (`#10B981`) aesthetic, responsive CSS Grid layouts, custom SVG progress rings, bar charts, interactive modals, print-ready plan/report styles, and custom photorealistic studio visuals stored locally in `static/images/`.

---

## 11. Screenshots and Test Results

- Automated test results and 8 verified end-to-end inference traces are documented in [TEST_CASES_AND_OUTPUTS.md](TEST_CASES_AND_OUTPUTS.md) (**17/17 tests passing in 7.22s**).
- Captured visual screenshots are stored inside `docs/screenshots/` once collected during browser verification (homepage, rule simulator with live Knee Pain conflict override, dashboard analytics, and personalized workout plan with regeneration).

---

## 12. Conclusion and Future Enhancements

### Conclusion
FitRule AI demonstrates that a **Production Rule-Based Expert System** provides an exceptionally reliable, safe, and transparent foundation for personalized fitness recommendation. By combining database-driven IF–THEN rules, deterministic priority conflict resolution, safety overrides, and a modern full-stack web experience, the application satisfies both classical AI expert-system rigor and real-world software engineering standards.

### Future Enhancements
1. **Admin Rule Studio:** Web UI allowing certified trainers to create, edit, version, and toggle `Production_Rules` live without code edits.
2. **Adaptive Progressive Overload:** Automatically inspect `Workout_Progress` streaks and difficulty ratings to suggest reps/weight progression rules.
3. **Wearable Integration:** Ingest heart-rate zones and step counts from smartwatches to dynamically adjust daily recovery rules.
4. **Video Form Guidance & Timers:** Embed interactive interval timers (Tabata/EMOM) and looping exercise form demonstrations.
5. **Multi-Language Support & PWA Mode:** Installable mobile web app with offline workout viewing.
