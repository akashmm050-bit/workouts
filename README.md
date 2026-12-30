# FitRule AI — Workout Recommender Using Production Rules

A full-stack, responsive **AI Expert System** web application that recommends personalized daily and weekly workouts using a genuine **forward-chaining IF–THEN production rule inference engine** with **priority & specificity conflict resolution**, safety overrides, explainable reasoning traces, plan regeneration, and progress tracking.

---

## Key Features

- **Genuine Production Rule Engine (`engine/rule_engine.py`)**: Evaluates **31 active IF–THEN rules** stored in SQLite as structured condition ASTs (`all`, `any`, `not`, `eq`, `neq`, `in`, `not_in`, `lt`, `lte`, `gt`, `gte`, `contains`, `not_contains`, `is_true`, `is_false`).
- **Priority & Specificity Conflict Resolution**: Safety rules (`R19–R24`, Priority `92–98`) cleanly override conflicting goal recommendations (`R01–R30`, Priority `78–88`), and express-time/location constraints (`R04`, `R06`) cap duration and equipment automatically.
- **Working Memory Fact Derivation (`engine/facts.py`)**: Computes BMI, BMI category, age group, BMR estimate, time tier, equipment flags, and limitation flags from 11 user inputs.
- **Fallback Guarantee (`R99`)**: Activates automatically when no primary `RECOMMEND` rule matches an unusual profile input.
- **Full Transparency & Live Simulator (`/rules`)**: Inspect every IF–THEN rule sorted by priority and test hypothetical profiles interactively without changing saved data.
- **Regeneration & Variety**: One-click **↻ Regenerate Plan** rotates safe eligible exercises deterministically while honoring all active safety, location, equipment, and duration rules.
- **43 Curated Exercises across 6 Categories**: Cardio, Strength Training, Yoga, Weight Loss, Muscle Building, and Flexibility—each with step-by-step instructions, target muscles, safety notes, contraindications, and custom artwork.
- **Weekly 7-Day Adaptive Calendar & Progress Analytics**: Log completed/partial/skipped sessions, track streaks, weekly adherence rings, 7-day active minutes chart, calories burned, and category balance.
- **Authentication & Input Validation**: Salted password hashing via Werkzeug (`generate_password_hash` / `check_password_hash`), HTTP-only session cookies, ownership checks on progress entries, and friendly HTML/JSON error handlers.

---

## Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML5, CSS3 (Dark Navy, White & Emerald Green design system), Vanilla JavaScript |
| Backend | Python 3.10+ (tested on 3.14.6), Flask 3.1, Werkzeug 3.1 |
| Database | SQLite 3 (6 normalized tables with foreign keys and `CHECK` constraints) |
| AI Logic | Custom Python Forward-Chaining Production Rule Inference Engine |
| Testing | `pytest` (unit + integration test suites) |

---

## Project Structure

```text
workouts/
├── app.py                        # Flask application factory & entry point
├── config.py                     # Configuration, secret key persistence, DB path
├── requirements.txt              # Python dependencies
├── README.md                     # Setup, usage, API & testing guide
├── database/
│   ├── db.py                     # SQLite connection, schema init & teardown
│   ├── schema.sql                # 6 required tables + indexes + constraints
│   └── seed.py                   # 43 exercises, 31 production rules & demo user
├── engine/
│   ├── facts.py                  # Input validation & working memory derivation
│   ├── rule_engine.py            # AST evaluator, inference, conflict resolution
│   └── scheduler.py              # 7-day weekly workout schedule builder
├── routes/
│   ├── auth_routes.py            # Register, login, logout & route guards
│   ├── page_routes.py            # Server-rendered pages & progress aggregation
│   └── api_routes.py             # REST API endpoints (/api/*)
├── static/
│   ├── css/                      # Design system (main.css) & page styles (pages.css)
│   ├── js/                       # Modular UI scripts (profile, rules, dashboard, etc.)
│   └── images/                   # Local hero & 6 category fitness images
├── templates/                    # Jinja2 templates for all pages + auth + errors
├── tests/
│   ├── test_rule_engine.py       # Unit tests for rules, conflicts, fallback, regeneration
│   └── test_app.py               # Integration tests for auth, API, CRUD & errors
└── docs/
    ├── PROJECT_DOCUMENTATION.md  # Full academic/engineering report & Mermaid diagrams
    ├── TEST_CASES_AND_OUTPUTS.md # Verified test cases and actual engine outputs
    └── screenshots/              # Captured application screenshots
```

---

## Database Tables

1. `Users` — Registered accounts with hashed passwords
2. `Fitness_Profile` — Age, gender (optional), weight, height, derived BMI, goal, experience, available time, location, equipment, limitations, preferences, days/week
3. `Workout_Exercises` — 43 exercises across 6 categories with instructions, muscles, contraindications, calories, and images
4. `Production_Rules` — 31 declarative IF–THEN rules with priority, specificity, type, JSON condition AST, and explanation
5. `Workout_Recommendations` — Saved plans with matched rules trace, conflict resolution log, daily exercises, and 7-day schedule
6. `Workout_Progress` — Logged sessions, dates, durations, calories, difficulty, status, and notes

---

## Quick Start (Installation & Execution)

### 1. Clone or open the workspace folder
```powershell
cd c:\Users\User\Downloads\workouts
```

### 2. Create and activate a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
*(If PowerShell blocks `Activate.ps1`, you can call `.\.venv\Scripts\python.exe` directly without activating.)*

### 3. Install dependencies
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 4. Run the application
```powershell
.\.venv\Scripts\python.exe app.py
```
The database (`instance/workout_expert.db`) is automatically created and seeded on first startup.

Open your browser at: **http://127.0.0.1:5000**

### Demo Account (Pre-Seeded)
- **Email:** `demo@fitrule.ai`
- **Password:** `DemoPass123!`

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
All **17 unit and integration tests** cover database schema, AST evaluation, rules `R01–R06`, safety conflict resolution (`R19–R24`), BMI modifiers (`R17–R18`), fallback (`R99`), safe regeneration, authentication guards, input validation, API endpoints, and error handling.

---

## Key REST API Endpoints

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Server health, active rule count & exercise count |
| `GET` | `/api/exercises` | Public | List/filter exercises (`category`, `difficulty`, `location`, `search`) |
| `GET` | `/api/rules` | Public | List/filter production rules (`category`, `rule_type`) |
| `POST` | `/api/rules/simulate` | Public | Run live inference on arbitrary profile input |
| `GET` / `PUT` | `/api/profile` | Login | Fetch or save fitness profile & auto-generate plan |
| `POST` | `/api/recommendations/generate` | Login | Run rule engine for saved profile |
| `POST` | `/api/recommendations/regenerate` | Login | Generate a new safe variation (`variant_seed + 1`) |
| `GET` / `POST` | `/api/progress` | Login | View progress analytics or log a workout session |
| `DELETE` | `/api/progress/<id>` | Login | Delete an owned progress log |
| `POST` | `/api/schedule/complete-day` | Login | Mark a weekday from the weekly schedule complete |

---

## Documentation & Reports

- In-app interactive docs: **http://127.0.0.1:5000/docs**
- Full report with architecture, Use Case, ER diagram & flowchart: [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md)
- Verified sample test cases & outputs: [docs/TEST_CASES_AND_OUTPUTS.md](docs/TEST_CASES_AND_OUTPUTS.md)

> **Disclaimer:** FitRule AI is an educational expert system demonstration. Always consult a qualified healthcare or fitness professional before beginning a new exercise program, especially if managing medical conditions or injuries.


---

## Latest Upgrades (Google OAuth, AI Body/Exercise Analysis & PDF/CSV Exports)

### Google OAuth 2.0 Sign-In & Registration
- Unified **Log In | Create Account** tabs with **Continue with Google** / **Sign up with Google** on `/login` and `/register`.
- The flow uses Authlib, checks OAuth state, requests the Google user profile, and requires Google's `email_verified` claim before account creation or linking. Existing local password hashes are preserved when a verified Google email is linked.
- The local `.env` file is ignored by Git. Create it from the example only when it does not already exist:

  ```powershell
  if (-not (Test-Path .env)) { Copy-Item .env.example .env }
  notepad .env
  ```

- In `.env`, paste the real values from Google Cloud Console into `GOOGLE_CLIENT_ID=` and `GOOGLE_CLIENT_SECRET=`. Keep the callback exactly `GOOGLE_REDIRECT_URI=http://127.0.0.1:5000/auth/google/callback`. Generate a Flask session secret with `python -c "import secrets; print(secrets.token_hex(32))"` and paste the output after `SECRET_KEY=`. Keep `SESSION_COOKIE_SECURE=false` for local HTTP; set it to `true` when the app is served over HTTPS. Restart the app after editing `.env`.
- To create the Google credentials:
  1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
  2. Open **Google Auth Platform** and configure the consent screen/branding: app name, support email, audience, and developer contact email. The app requests only `openid`, `email`, and `profile`.
  3. If using an **External** audience while the app is in **Testing**, open **Audience → Test users → Add users** and add the Google account email you will use to test sign-in.
  4. Open **Clients → Create client**, choose **Web application**, and add `http://127.0.0.1:5000` under **Authorized JavaScript origins**.
  5. Add `http://127.0.0.1:5000/auth/google/callback` under **Authorized redirect URIs**, then create the client.
  6. Copy the displayed **Client ID** into `GOOGLE_CLIENT_ID=` and **Client secret** into `GOOGLE_CLIENT_SECRET=` in the local `.env`. Do not paste either value into source code or commit `.env`.
- Install the project requirements with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then run `.\.venv\Scripts\python.exe app.py` and open `http://127.0.0.1:5000/login`. If credentials are missing, the login button shows setup instructions instead of simulating a login.

### AI Auto-Build & Exercise Library Compatibility Analysis
- **My Plan (`/recommendations`)**: Features **AI Body & Metabolic Analysis** (archetype, BMI, BMR/TDEE, daily calories, protein, target HR zone, hydration, sleep, split) and **✦ AI Auto-Build Body Plan** with body-focus selection (`Auto`, `Full Body`, `Upper Body`, `Lower Body`, `Core & Stability`, `Fat Loss & Cardio`, `Mobility & Posture`).
- **Exercise Library (`/exercises`)**: Every card and modal includes **✦ Analyze AI** (0–100% compatibility score, supporting/blocking rules, personalized prescription, weight-adjusted calorie burn, and safer alternatives) plus **✦ AI Analyze Filtered Set**.
- **Rule Engine & Live Simulator (`/rules`)**: Auto-analyzes on every field change (toggleable), builds both the daily workout and 7-day schedule automatically, lets logged-in users click **Save as My Workout Plan**, and exports simulation results directly to PDF/CSV.

### Downloadable PDF & CSV Reports
| Report | PDF Endpoint | CSV Endpoint |
| --- | --- | --- |
| Workout Plan + AI Body Analysis + Rules | `GET /api/export/plan.pdf` | `GET /api/export/plan.csv` |
| 7-Day Weekly Schedule | `GET /api/export/schedule.pdf` | `GET /api/export/schedule.csv` |
| Workout Progress & Analytics | `GET /api/export/progress.pdf` | `GET /api/export/progress.csv` |
| Production Rules Knowledge Base | `GET /api/export/rules.pdf` | `GET /api/export/rules.csv` |
| Exercise Library (supports filters) | `GET /api/export/exercises.pdf` | `GET /api/export/exercises.csv` |
| Live Rule Simulator Report | `POST /api/export/simulation.pdf` | `POST /api/export/simulation.csv` |
| Full Executive Fitness Report | `GET /api/export/full-report.pdf` | — |
