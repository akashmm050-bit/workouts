-- SQLite Schema: Workout Recommender Using Production Rules
-- Implements all 6 required domain tables with foreign keys and indexes.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    auth_provider TEXT NOT NULL DEFAULT 'local',
    google_sub TEXT,
    avatar_url TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Fitness_Profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    age INTEGER NOT NULL CHECK (age BETWEEN 13 AND 100),
    gender TEXT DEFAULT 'Prefer not to say',
    weight_kg REAL NOT NULL CHECK (weight_kg BETWEEN 25 AND 300),
    height_cm REAL NOT NULL CHECK (height_cm BETWEEN 100 AND 250),
    bmi REAL NOT NULL,
    bmi_category TEXT NOT NULL,
    fitness_goal TEXT NOT NULL,
    experience_level TEXT NOT NULL,
    available_time_min INTEGER NOT NULL CHECK (available_time_min BETWEEN 10 AND 180),
    workout_location TEXT NOT NULL,
    equipment_json TEXT NOT NULL DEFAULT '["None"]',
    limitations_json TEXT NOT NULL DEFAULT '["None"]',
    preferences_json TEXT NOT NULL DEFAULT '[]',
    days_per_week INTEGER NOT NULL DEFAULT 4 CHECK (days_per_week BETWEEN 2 AND 7),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES Users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS Workout_Exercises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    secondary_tags_json TEXT NOT NULL DEFAULT '[]',
    difficulty TEXT NOT NULL CHECK (difficulty IN ('Beginner', 'Intermediate', 'Advanced')),
    duration_min INTEGER NOT NULL CHECK (duration_min BETWEEN 2 AND 60),
    sets_reps TEXT NOT NULL,
    rest_seconds INTEGER NOT NULL DEFAULT 45,
    calories_per_session INTEGER NOT NULL DEFAULT 50,
    equipment_required_json TEXT NOT NULL DEFAULT '["None"]',
    location TEXT NOT NULL CHECK (location IN ('Home', 'Gym', 'Both')),
    target_muscles TEXT NOT NULL,
    instructions_json TEXT NOT NULL,
    safety_notes TEXT NOT NULL,
    contraindications_json TEXT NOT NULL DEFAULT '[]',
    image_url TEXT NOT NULL,
    is_low_impact INTEGER NOT NULL DEFAULT 1,
    is_short_friendly INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS Production_Rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    priority INTEGER NOT NULL CHECK (priority BETWEEN 1 AND 100),
    specificity INTEGER NOT NULL DEFAULT 1,
    rule_type TEXT NOT NULL CHECK (rule_type IN ('RECOMMEND', 'CONSTRAINT', 'MODIFY', 'SAFETY', 'FALLBACK')),
    condition_json TEXT NOT NULL,
    condition_text TEXT NOT NULL,
    action_json TEXT NOT NULL,
    action_text TEXT NOT NULL,
    explanation TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS Workout_Recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    session_id TEXT NOT NULL,
    generated_at TEXT NOT NULL DEFAULT (datetime('now')),
    variant_seed INTEGER NOT NULL DEFAULT 0,
    plan_title TEXT NOT NULL,
    plan_summary TEXT NOT NULL,
    estimated_duration_min INTEGER NOT NULL,
    estimated_calories INTEGER NOT NULL,
    difficulty_level TEXT NOT NULL,
    intensity_cap TEXT NOT NULL DEFAULT 'Normal',
    input_snapshot_json TEXT NOT NULL,
    derived_facts_json TEXT NOT NULL,
    matched_rules_json TEXT NOT NULL,
    conflict_resolution_json TEXT NOT NULL,
    exercises_json TEXT NOT NULL,
    weekly_schedule_json TEXT NOT NULL,
    safety_adjustments_json TEXT NOT NULL,
    ai_analysis_json TEXT NOT NULL DEFAULT '{}',
    fallback_used INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES Users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS Workout_Progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    recommendation_id INTEGER,
    exercise_id INTEGER,
    exercise_name TEXT NOT NULL,
    category TEXT NOT NULL,
    workout_date TEXT NOT NULL,
    day_of_week TEXT NOT NULL,
    duration_min INTEGER NOT NULL CHECK (duration_min BETWEEN 1 AND 240),
    calories_burned INTEGER NOT NULL DEFAULT 0,
    difficulty_completed TEXT NOT NULL DEFAULT 'Beginner',
    status TEXT NOT NULL DEFAULT 'Completed' CHECK (status IN ('Completed', 'Partial', 'Skipped')),
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES Users (id) ON DELETE CASCADE,
    FOREIGN KEY (recommendation_id) REFERENCES Workout_Recommendations (id) ON DELETE SET NULL,
    FOREIGN KEY (exercise_id) REFERENCES Workout_Exercises (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_fitness_profile_user ON Fitness_Profile (user_id);
CREATE INDEX IF NOT EXISTS idx_exercises_category ON Workout_Exercises (category);
CREATE INDEX IF NOT EXISTS idx_exercises_difficulty ON Workout_Exercises (difficulty);
CREATE INDEX IF NOT EXISTS idx_rules_priority ON Production_Rules (priority DESC, specificity DESC);
CREATE INDEX IF NOT EXISTS idx_recommendations_user ON Workout_Recommendations (user_id, generated_at DESC);
CREATE INDEX IF NOT EXISTS idx_progress_user_date ON Workout_Progress (user_id, workout_date DESC);
