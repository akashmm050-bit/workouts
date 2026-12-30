# Sample Test Cases and Verified Inference Outputs

All outputs below were generated directly by executing `engine.rule_engine.InferenceEngine.recommend()` against the seeded SQLite database (`31` active production rules, `43` exercises across 6 categories) and verified with `pytest` (**17 passed in 7.22s**).

---

## Summary Table

| ID | Scenario | BMI (Derived) | Matched Rules (Priority Order) | Intensity Cap | Duration | Est. kcal | Conflicts Resolved | Fallback |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **TC1** | Beginner Weight Loss at Home (No Equipment) | 25.8 (Overweight) | `R01`, `R04` | Normal | 35 min | 305 | 0 | No |
| **TC2** | Beginner Muscle Gain at Home | 21.6 (Normal) | `R02`, `R04` | Normal | 40 min | 312 | 0 | No |
| **TC3** | Flexibility & Calm Yoga | 22.0 (Normal) | `R14`, `R03` | Normal | 35 min | 124 | 1 | No |
| **TC4** | Advanced Endurance at Gym (55 min) | 22.1 (Normal) | `R05`, `R26` | Normal | 55 min | 666 | 0 | No |
| **TC5** | Express 18-Min Dumbbell Muscle Gain | 24.2 (Normal) | `R09`, `R06` | Normal | 18 min | 158 | 1 | No |
| **TC6** | Conflict: Weight Loss + Knee Pain | 28.4 (Overweight) | `R20`, `R01`, `R04` | Normal | 30 min | 191 | 1 | No |
| **TC7** | Senior Beginner + High Blood Pressure + Low Impact | 29.1 (Overweight) | `R23`, `R19`, `R01`, `R04`, `R25`, `R27` | Low-Moderate | 30 min | 194 | 4 | No |
| **TC8** | Unmapped Goal Fallback (`Posture Rehabilitation`) | 23.5 (Normal) | `R04`, `R99` | Normal | 25 min | 174 | 0 | **Yes** |

---

## Detailed Case Outputs

### TC1 — Beginner Weight Loss at Home (No Equipment)
- **Input:** Age 26, Male, 79 kg, 175 cm, Goal `Weight Loss`, Experience `Beginner`, 35 min, `Home`, Equipment `["None"]`, Limitations `["None"]`.
- **Plan Title:** Beginner Fat-Burn & Cardio Starter
- **Matched Rules:** `R01` (P=82, PRIMARY_ANCHOR), `R04` (P=74, CONSTRAINT_APPLIED)
- **Recommended Exercises (35 min total, ~305 kcal):**
  1. `Beginner Jogging` — 8 min (`R01`)
  2. `Brisk Walking` — 10 min (`R01`)
  3. `Jumping Jacks` — 4 min (`R01`)
  4. `Low-Impact Cardio Circuit` — 8 min (`R01`)
  5. `Bodyweight Squats` — 5 min (`R01`)
- **Verification:** Every exercise has `equipment_required = ["None"]` and `location` in `Home`/`Both`.

### TC2 — Beginner Muscle Gain at Home
- **Input:** Age 22, Female, 58 kg, 164 cm, Goal `Muscle Gain`, Experience `Beginner`, 40 min, `Home`, Equipment `["None"]`.
- **Plan Title:** Beginner Foundational Strength Plan
- **Matched Rules:** `R02` (P=83, PRIMARY_ANCHOR), `R04` (P=74, CONSTRAINT_APPLIED)
- **Recommended Exercises (40 min total, ~312 kcal):**
  1. `Bodyweight Squats` — 9 min (`R02`)
  2. `Glute Bridge` — 7 min (`R02`)
  3. `Plank Hold` — 6 min (`R02`)
  4. `Push-Ups` — 9 min (`R02`)
  5. `Reverse Lunges` — 9 min (`R02`)

### TC3 — Flexibility & Calm Yoga (Multi-Goal Priority Ranking)
- **Input:** Age 35, Female, 62 kg, 168 cm, Goal `Flexibility`, Experience `Beginner`, 35 min, `Home`, Equipment `["Yoga Mat"]`, Preferences `["Calm & Mindful"]`.
- **Plan Title:** Calm Mind & Restorative Movement
- **Matched Rules:** `R14` (P=82, PRIMARY_ANCHOR), `R03` (P=80, SECONDARY_GOAL)
- **Conflict Resolution Log:**
  > Multiple goal rules matched. `R14` (Stress Relief & Mindfulness, Priority 82, Specificity 2) selected as primary plan anchor over `R03` (P=80), which contributed secondary exercise diversity.
- **Recommended Exercises (35 min total, ~124 kcal):**
  1. `Cat-Cow Mobility Flow` — 4 min (`R03`, `R14`)
  2. `Gentle Hatha Yoga` — 10 min (`R03`, `R14`)
  3. `Box Breathing & Mobility Flow` — 6 min (`R14`)
  4. `Restorative Evening Stretch` — 8 min (`R14`)
  5. `Full-Body Stretching Flow` — 7 min (`R03`)

### TC4 — Advanced Endurance at Gym (Extended 55 min)
- **Input:** Age 27, Male, 70 kg, 178 cm, Goal `Endurance`, Experience `Advanced`, 55 min, `Gym`, Equipment `["Kettlebell", "Jump Rope", "Gym Machines"]`, Preferences `["High Energy"]`.
- **Plan Title:** Advanced Interval & Endurance Lab
- **Matched Rules:** `R05` (P=86, PRIMARY_ANCHOR), `R26` (P=64, MODIFIER_APPLIED)
- **Recommended Exercises (55 min total, ~666 kcal):**
  1. `Burpee Conditioning Circuit` — 7 min (`R05`)
  2. `Full-Body Stretching Flow` — 7 min (`R05`, `R26`)
  3. `HIIT Interval Sprints` — 10 min (`R05`)
  4. `Jump Rope Cardio` — 8 min (`R05`)
  5. `Kettlebell EMOM Swings` — 8 min (`R05`)
  6. `Tempo Endurance Run` — 15 min (`R05`)

### TC5 — Express 18-Min Dumbbell Muscle Gain (Time Cap Constraint)
- **Input:** Age 29, Male, 75 kg, 176 cm, Goal `Muscle Gain`, Experience `Intermediate`, 18 min, `Home`, Equipment `["Dumbbells"]`.
- **Plan Title:** Intermediate Dumbbell Muscle Builder
- **Matched Rules:** `R09` (P=85, PRIMARY_ANCHOR), `R06` (P=76, CONSTRAINT_APPLIED)
- **Conflict Resolution Log:**
  > `R06` (Express Limited-Time Session, P=76) enforced Express format capping session to `<= 20 min` (user time budget: `18 min`).
- **Recommended Exercises (18 min total, ~158 kcal):**
  1. `Dumbbell Bench Press` — 6 min (`R09`)
  2. `Dumbbell Bent-Over Rows` — 6 min (`R09`)
  3. `Dumbbell Goblet Squats` — 6 min (`R09`)

### TC6 — Safety Override: Weight Loss + Knee Pain
- **Input:** Age 34, Female, 82 kg, 170 cm, Goal `Weight Loss`, Experience `Beginner`, 30 min, `Home`, Equipment `["None"]`, Limitations `["Knee Pain"]`.
- **Plan Title:** Beginner Fat-Burn & Cardio Starter
- **Matched Rules:** `R20` (P=98, SAFETY_ENFORCED), `R01` (P=82, PRIMARY_ANCHOR), `R04` (P=74, CONSTRAINT_APPLIED)
- **Conflict Resolution Log:**
  > `R20` (Knee Pain Protection, Priority 98) OVERRODE `R01` (Beginner Weight Loss, Priority 82) — removed `Beginner Jogging`, `Jumping Jacks`.
- **Recommended Exercises (30 min total, ~191 kcal — 100% low-impact & knee-safe):**
  1. `Brisk Walking` — 8 min (`R01`, `R20`)
  2. `Low-Impact Cardio Circuit` — 6 min (`R01`, `R20`)
  3. `Bodyweight Squats` — 5 min (`R01`)
  4. `Full-Body Stretching Flow` — 4 min (`R01`)
  5. `Gentle Hatha Yoga` — 7 min (`R20`)

### TC7 — Senior Beginner + High Blood Pressure (Multi-Rule Safety Stack)
- **Input:** Age 62, Male, 86 kg, 172 cm, Goal `Weight Loss`, Experience `Beginner`, 30 min, `Home`, Equipment `["None"]`, Limitations `["High Blood Pressure"]`, Preferences `["Low Impact"]`.
- **Intensity Cap:** `Low-Moderate` (cascaded down from `Normal` → `Moderate` → `Low-Moderate`).
- **Matched Rules (6 active):** `R23` (P=95), `R19` (P=92), `R01` (P=82), `R04` (P=74), `R25` (P=72), `R27` (P=66).
- **Conflict Resolution Log (4 entries):**
  1. `R23` (Cardiopulmonary Safety Cap, P=95) lowered intensity ceiling from `Normal` to `Moderate`.
  2. `R19` (Senior Beginner Safety, P=92) lowered intensity ceiling from `Moderate` to `Low-Moderate`.
  3. `R19` (Senior Beginner Safety, P=92) OVERRODE `R01` (P=82) — removed `Beginner Jogging`.
  4. `R23` (Cardiopulmonary Safety Cap, P=95) OVERRODE `R01` (P=82) — removed `Jumping Jacks`.
- **Recommended Exercises (30 min total, ~194 kcal):**
  1. `Brisk Walking` — 8 min (`R01`, `R19`, `R23`, `R27`)
  2. `Gentle Hatha Yoga` — 7 min (`R19`, `R23`, `R27`)
  3. `Bodyweight Squats` — 4 min (`R01`, `R19`)
  4. `Low-Impact Cardio Circuit` — 7 min (`R01`, `R27`)
  5. `Cat-Cow Mobility Flow` — 4 min (`R19`, `R25`)

### TC8 — Unmapped Goal Fallback (`R99`)
- **Input:** Age 30, 68 kg, 170 cm, Goal `Posture Rehabilitation` (not mapped to any primary `RECOMMEND` rule), Experience `Beginner`, 25 min, `Home`, Equipment `["None"]`.
- **Fallback Triggered:** `True` (`R99` Priority 10).
- **Plan Title:** Balanced Safe Wellness Fallback Plan
- **Matched Rules:** `R04` (P=74, CONSTRAINT_APPLIED), `R99` (P=10, FALLBACK_ACTIVE).
- **Recommended Exercises (25 min total, ~174 kcal):**
  1. `Bird-Dog Core Stability` — 4 min (`R99`)
  2. `Bodyweight Squats` — 5 min (`R99`)
  3. `Brisk Walking` — 7 min (`R99`)
  4. `Full-Body Stretching Flow` — 4 min (`R99`)
  5. `Beginner Jogging` — 5 min (`R99`)

---

## Automated `pytest` Execution Output

```text
platform win32 -- Python 3.14.6, pytest-8.4.2, pluggy-1.7.0
collected 17 items

tests/test_app.py::test_public_pages_and_health PASSED                   [  5%]
tests/test_app.py::test_protected_routes_require_login PASSED            [ 11%]
tests/test_app.py::test_register_profile_recommend_regenerate_progress_lifecycle PASSED [ 17%]
tests/test_app.py::test_simulator_and_error_handlers PASSED              [ 23%]
tests/test_rule_engine.py::test_required_tables_and_seed_counts PASSED   [ 29%]
tests/test_rule_engine.py::test_bmi_and_validation PASSED                [ 35%]
tests/test_rule_engine.py::test_condition_ast_operators PASSED           [ 41%]
tests/test_rule_engine.py::test_rule_01_beginner_weight_loss_and_rule_04_bodyweight_home PASSED [ 47%]
tests/test_rule_engine.py::test_rule_02_beginner_muscle_gain PASSED      [ 52%]
tests/test_rule_engine.py::test_rule_03_flexibility_goal PASSED          [ 58%]
tests/test_rule_engine.py::test_rule_05_advanced_endurance PASSED        [ 64%]
tests/test_rule_engine.py::test_rule_06_express_time_cap PASSED          [ 70%]
tests/test_rule_engine.py::test_safety_conflict_resolution_knee_pain PASSED [ 76%]
tests/test_rule_engine.py::test_safety_conflict_resolution_back_shoulder_cardio_wrist PASSED [ 82%]
tests/test_rule_engine.py::test_biometric_bmi_and_senior_rules PASSED    [ 88%]
tests/test_rule_engine.py::test_fallback_rule_activates_for_unmapped_goal PASSED [ 94%]
tests/test_rule_engine.py::test_regeneration_varies_plan_safely PASSED   [100%]

17 passed in 7.22s
```
