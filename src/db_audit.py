from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.config import DEFAULT_CONFIG, DB_PATH, SQL_DIR, ExperimentConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuditSummary:
    raw_sessions: int
    duplicate_beacons_removed: int
    bot_and_qa_removed: int
    out_of_window_removed: int
    assignment_mismatch_removed: int
    cross_variant_user_sessions_removed: int
    total_mismatched_exposures_removed: int
    clean_audited_sessions: int
    clean_unique_users: int
    raw_control_sessions: int
    raw_treatment_sessions: int
    clean_control_sessions: int
    clean_treatment_sessions: int


def run_sql_audit(
    db_path: Path = DB_PATH,
    sql_dir: Path = SQL_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    audit_sql = (sql_dir / "02_audit_exposures.sql").read_text(encoding="utf-8")
    funnel_sql = (sql_dir / "03_funnel_aggregation.sql").read_text(encoding="utf-8")

    with sqlite3.connect(db_path) as conn:
        conn.executescript(audit_sql)
        conn.executescript(funnel_sql)
        conn.commit()

        attrition_df = pd.read_sql_query(
            "SELECT step_order, audit_stage, session_count "
            "FROM audit_attrition_summary ORDER BY step_order",
            conn,
        )
        clean_df = pd.read_sql_query(
            "SELECT * FROM clean_experiment_sessions",
            conn,
        )

    return attrition_df, clean_df


def pandas_cross_validate_audit(
    db_path: Path = DB_PATH,
    cfg: ExperimentConfig = DEFAULT_CONFIG,
) -> tuple[pd.DataFrame, dict[str, int]]:
    with sqlite3.connect(db_path) as conn:
        raw_sessions = pd.read_sql_query(
            "SELECT * FROM session_events WHERE experiment_id = ?",
            conn,
            params=(cfg.experiment_id,),
        )
        assignments = pd.read_sql_query(
            "SELECT user_id, assigned_variant FROM experiment_assignments "
            "WHERE experiment_id = ?",
            conn,
            params=(cfg.experiment_id,),
        )

    raw_count = len(raw_sessions)
    raw_ctrl = int((raw_sessions["exposed_variant"] == "control").sum())
    raw_treat = int((raw_sessions["exposed_variant"] == "treatment").sum())

    deduped = raw_sessions.sort_values("session_start_ts").drop_duplicates(
        subset=["session_id"], keep="first"
    )
    dupes_removed = raw_count - len(deduped)

    human = deduped[deduped["is_bot_or_qa"] == 0].copy()
    bots_removed = len(deduped) - len(human)

    in_window = human[
        (human["session_start_ts"] >= cfg.start_date)
        & (human["session_start_ts"] <= cfg.end_date)
    ].copy()
    oow_removed = len(human) - len(in_window)

    merged = in_window.merge(assignments, on="user_id", how="inner")
    variant_n = merged.groupby("user_id")["exposed_variant"].nunique()
    cross_users = set(variant_n[variant_n > 1].index)

    is_cross = merged["user_id"].isin(cross_users)
    is_mismatch = (~is_cross) & (
        merged["exposed_variant"] != merged["assigned_variant"]
    )

    cross_removed = int(is_cross.sum())
    mismatch_removed = int(is_mismatch.sum())

    clean = merged[~is_cross & ~is_mismatch].copy()
    clean = clean.rename(columns={"assigned_variant": "variant"})

    counts = {
        "raw_session_events": raw_count,
        "duplicate_beacons_removed": dupes_removed,
        "bot_and_qa_removed": bots_removed,
        "out_of_window_removed": oow_removed,
        "assignment_mismatch_removed": mismatch_removed,
        "cross_variant_user_sessions_removed": cross_removed,
        "clean_audited_sessions": len(clean),
        "raw_control_sessions": raw_ctrl,
        "raw_treatment_sessions": raw_treat,
    }
    return clean, counts


def execute_full_audit(
    db_path: Path = DB_PATH,
    sql_dir: Path = SQL_DIR,
    cfg: ExperimentConfig = DEFAULT_CONFIG,
) -> tuple[pd.DataFrame, AuditSummary]:
    attrition_df, sql_clean_df = run_sql_audit(db_path=db_path, sql_dir=sql_dir)
    pd_clean_df, pd_counts = pandas_cross_validate_audit(db_path=db_path, cfg=cfg)

    sql_map = dict(zip(attrition_df["audit_stage"], attrition_df["session_count"]))

    for stage in [
        "raw_session_events",
        "duplicate_beacons_removed",
        "bot_and_qa_removed",
        "out_of_window_removed",
        "assignment_mismatch_removed",
        "cross_variant_user_sessions_removed",
        "clean_audited_sessions",
    ]:
        if int(sql_map[stage]) != int(pd_counts[stage]):
            raise AssertionError(
                f"SQL vs Pandas audit mismatch at {stage}: "
                f"SQL={sql_map[stage]} vs Pandas={pd_counts[stage]}"
            )

    if set(sql_clean_df["session_id"]) != set(pd_clean_df["session_id"]):
        raise AssertionError("SQL and Pandas clean session ID sets diverged.")

    # Total mismatched exposures removed = edge-cache assignment mismatches + cross-variant user sessions
    total_mismatched = int(
        sql_map["assignment_mismatch_removed"]
        + sql_map["cross_variant_user_sessions_removed"]
    )

    clean_ctrl = int((sql_clean_df["variant"] == "control").sum())
    clean_treat = int((sql_clean_df["variant"] == "treatment").sum())

    summary = AuditSummary(
        raw_sessions=int(sql_map["raw_session_events"]),
        duplicate_beacons_removed=int(sql_map["duplicate_beacons_removed"]),
        bot_and_qa_removed=int(sql_map["bot_and_qa_removed"]),
        out_of_window_removed=int(sql_map["out_of_window_removed"]),
        assignment_mismatch_removed=int(sql_map["assignment_mismatch_removed"]),
        cross_variant_user_sessions_removed=int(
            sql_map["cross_variant_user_sessions_removed"]
        ),
        total_mismatched_exposures_removed=total_mismatched,
        clean_audited_sessions=int(sql_map["clean_audited_sessions"]),
        clean_unique_users=int(sql_clean_df["user_id"].nunique()),
        raw_control_sessions=pd_counts["raw_control_sessions"],
        raw_treatment_sessions=pd_counts["raw_treatment_sessions"],
        clean_control_sessions=clean_ctrl,
        clean_treatment_sessions=clean_treat,
    )

    logger.info(
        "Audit complete & SQL/Pandas verified: raw=%d -> clean=%d (removed %d mismatched exposures)",
        summary.raw_sessions,
        summary.clean_audited_sessions,
        summary.total_mismatched_exposures_removed,
    )
    return sql_clean_df, summary
