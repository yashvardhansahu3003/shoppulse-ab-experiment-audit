from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from src.config import ExperimentConfig, SQL_DIR
from src.db_audit import execute_full_audit


def test_sql_and_pandas_audit_parity_and_filtering(tmp_path: Path) -> None:
    db_path = tmp_path / "test_audit.db"
    schema_sql = (SQL_DIR / "01_schema.sql").read_text(encoding="utf-8")

    cfg = ExperimentConfig(
        experiment_id="exp_2026_11_express_checkout",
        start_date="2026-11-02 00:00:00",
        end_date="2026-11-22 23:59:59",
    )

    assignments = pd.DataFrame(
        [
            ("u_clean_1", cfg.experiment_id, "control", "2026-11-02 01:00:00", "New"),
            ("u_clean_2", cfg.experiment_id, "treatment", "2026-11-02 02:00:00", "Returning"),
            ("u_mismatch", cfg.experiment_id, "treatment", "2026-11-03 01:00:00", "New"),
            ("u_cross", cfg.experiment_id, "control", "2026-11-03 01:00:00", "Returning"),
            ("u_bot", cfg.experiment_id, "control", "2026-11-03 01:00:00", "New"),
            ("u_oow", cfg.experiment_id, "treatment", "2026-11-01 01:00:00", "New"),
        ],
        columns=["user_id", "experiment_id", "assigned_variant", "assigned_at", "user_type"],
    )

    sessions = pd.DataFrame(
        [
            # Clean 1 (plus 1 duplicate beacon)
            ("s1", "u_clean_1", cfg.experiment_id, "control", "2026-11-02 01:05:00", "Homepage", "New", "Late Night (00-06)", "Mobile", 0, 1, 1, 0, 0, 0, 0.0),
            ("s1", "u_clean_1", cfg.experiment_id, "control", "2026-11-02 01:05:00", "Homepage", "New", "Late Night (00-06)", "Mobile", 0, 1, 1, 0, 0, 0, 0.0),
            # Clean 2
            ("s2", "u_clean_2", cfg.experiment_id, "treatment", "2026-11-02 02:10:00", "Search / SEM", "Returning", "Late Night (00-06)", "Desktop", 0, 1, 1, 1, 1, 1, 95.0),
            # Assignment mismatch (assigned treatment, exposed control)
            ("s3", "u_mismatch", cfg.experiment_id, "control", "2026-11-03 01:10:00", "Homepage", "New", "Late Night (00-06)", "Mobile", 0, 1, 0, 0, 0, 0, 0.0),
            # Cross-variant user (saw control then treatment -> both excluded)
            ("s4", "u_cross", cfg.experiment_id, "control", "2026-11-03 01:15:00", "Homepage", "Returning", "Late Night (00-06)", "Mobile", 0, 1, 1, 0, 0, 0, 0.0),
            ("s5", "u_cross", cfg.experiment_id, "treatment", "2026-11-04 01:15:00", "Homepage", "Returning", "Late Night (00-06)", "Mobile", 0, 1, 1, 0, 0, 0, 0.0),
            # Bot
            ("s6", "u_bot", cfg.experiment_id, "control", "2026-11-03 02:00:00", "Direct / Organic", "New", "Late Night (00-06)", "Desktop", 1, 1, 0, 0, 0, 0, 0.0),
            # Out of window
            ("s7", "u_oow", cfg.experiment_id, "treatment", "2026-11-01 23:59:00", "Homepage", "New", "Evening (18-24)", "Mobile", 0, 1, 0, 0, 0, 0, 0.0),
        ],
        columns=[
            "session_id", "user_id", "experiment_id", "exposed_variant", "session_start_ts",
            "landing_cohort", "user_type", "time_of_day", "device_type", "is_bot_or_qa",
            "landed", "viewed_product", "added_to_cart", "started_checkout", "purchased", "order_value_usd",
        ],
    )

    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema_sql)
        assignments.to_sql("experiment_assignments", conn, if_exists="append", index=False)
        sessions.to_sql("session_events", conn, if_exists="append", index=False)
        conn.commit()

    clean_df, summary = execute_full_audit(db_path=db_path, sql_dir=SQL_DIR, cfg=cfg)

    assert summary.raw_sessions == 8
    assert summary.duplicate_beacons_removed == 1
    assert summary.bot_and_qa_removed == 1
    assert summary.out_of_window_removed == 1
    assert summary.assignment_mismatch_removed == 1
    assert summary.cross_variant_user_sessions_removed == 2
    assert summary.total_mismatched_exposures_removed == 3
    assert summary.clean_audited_sessions == 2
    assert set(clean_df["session_id"]) == {"s1", "s2"}
