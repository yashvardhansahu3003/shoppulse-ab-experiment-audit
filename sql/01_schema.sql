-- ShopPulse A/B Experiment Warehouse Schema (SQLite)

DROP TABLE IF EXISTS clean_experiment_sessions;
DROP TABLE IF EXISTS session_events;
DROP TABLE IF EXISTS experiment_assignments;

CREATE TABLE experiment_assignments (
    user_id TEXT NOT NULL,
    experiment_id TEXT NOT NULL,
    assigned_variant TEXT NOT NULL CHECK (assigned_variant IN ('control', 'treatment')),
    assigned_at TEXT NOT NULL,
    user_type TEXT NOT NULL CHECK (user_type IN ('New', 'Returning')),
    PRIMARY KEY (user_id, experiment_id)
);

CREATE TABLE session_events (
    session_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    experiment_id TEXT NOT NULL,
    exposed_variant TEXT NOT NULL CHECK (exposed_variant IN ('control', 'treatment')),
    session_start_ts TEXT NOT NULL,
    landing_cohort TEXT NOT NULL,
    user_type TEXT NOT NULL CHECK (user_type IN ('New', 'Returning')),
    time_of_day TEXT NOT NULL,
    device_type TEXT NOT NULL,
    is_bot_or_qa INTEGER NOT NULL CHECK (is_bot_or_qa IN (0, 1)),
    landed INTEGER NOT NULL CHECK (landed IN (0, 1)),
    viewed_product INTEGER NOT NULL CHECK (viewed_product IN (0, 1)),
    added_to_cart INTEGER NOT NULL CHECK (added_to_cart IN (0, 1)),
    started_checkout INTEGER NOT NULL CHECK (started_checkout IN (0, 1)),
    purchased INTEGER NOT NULL CHECK (purchased IN (0, 1)),
    order_value_usd REAL NOT NULL DEFAULT 0.0
);

CREATE INDEX idx_sessions_user ON session_events (user_id);
CREATE INDEX idx_sessions_id ON session_events (session_id);
CREATE INDEX idx_sessions_ts ON session_events (session_start_ts);
CREATE INDEX idx_assignments_variant ON experiment_assignments (assigned_variant);
