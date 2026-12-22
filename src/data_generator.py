from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DEFAULT_CONFIG, DB_PATH, RAW_DATA_DIR, SQL_DIR, ExperimentConfig

logger = logging.getLogger(__name__)

LANDING_COHORTS = [
    "Homepage",
    "Search / SEM",
    "Paid Social",
    "Email Campaign",
    "Direct / Organic",
]
LANDING_WEIGHTS = [0.28, 0.26, 0.19, 0.12, 0.15]

DEVICES = ["Mobile", "Desktop", "Tablet"]
DEVICE_WEIGHTS = [0.61, 0.33, 0.06]

TIME_BUCKETS = [
    "Morning (06-12)",
    "Afternoon (12-18)",
    "Evening (18-24)",
    "Late Night (00-06)",
]


def _hour_to_time_bucket(hours: np.ndarray) -> np.ndarray:
    buckets = np.empty(len(hours), dtype=object)
    buckets[(hours >= 6) & (hours < 12)] = "Morning (06-12)"
    buckets[(hours >= 12) & (hours < 18)] = "Afternoon (12-18)"
    buckets[(hours >= 18) & (hours <= 23)] = "Evening (18-24)"
    buckets[(hours >= 0) & (hours < 6)] = "Late Night (00-06)"
    return buckets


def _generate_clean_core(
    rng: np.random.Generator, cfg: ExperimentConfig
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate clean base assignments and valid in-window sessions."""
    n_sessions = cfg.base_clean_target_sessions
    # ~18% of sessions come from repeat visits within the 21-day window
    n_users = int(round(n_sessions * 0.845))

    user_ids = np.array([f"usr_{i:07d}" for i in range(1, n_users + 1)])
    assigned_variants = rng.choice(
        ["control", "treatment"],
        size=n_users,
        p=[cfg.expected_control_share, cfg.expected_treatment_share],
    )
    user_types = rng.choice(["New", "Returning"], size=n_users, p=[0.58, 0.42])

    start_ts = pd.Timestamp(cfg.start_date)
    end_ts = pd.Timestamp(cfg.end_date)
    window_seconds = int((end_ts - start_ts).total_seconds())

    assign_offsets = rng.integers(0, window_seconds - 3600, size=n_users)
    assigned_at = start_ts + pd.to_timedelta(assign_offsets, unit="s")

    assignments_df = pd.DataFrame(
        {
            "user_id": user_ids,
            "experiment_id": cfg.experiment_id,
            "assigned_variant": assigned_variants,
            "assigned_at": assigned_at.strftime("%Y-%m-%d %H:%M:%S"),
            "user_type": user_types,
        }
    )

    # First session per user + extra repeat sessions (skewed toward Returning users)
    extra_needed = n_sessions - n_users
    repeat_weights = np.where(user_types == "Returning", 2.4, 0.7)
    repeat_weights = repeat_weights / repeat_weights.sum()
    repeat_user_idx = rng.choice(n_users, size=extra_needed, replace=True, p=repeat_weights)
    session_user_idx = np.concatenate([np.arange(n_users), repeat_user_idx])
    rng.shuffle(session_user_idx)

    s_user_ids = user_ids[session_user_idx]
    s_variant = assigned_variants[session_user_idx]
    s_user_type = user_types[session_user_idx]

    # Realistic intraday traffic curve (peaks in afternoon & evening)
    hour_probs = np.array(
        [
            0.015, 0.010, 0.008, 0.008, 0.010, 0.018,  # 00-05
            0.030, 0.042, 0.052, 0.058, 0.060, 0.062,  # 06-11
            0.064, 0.062, 0.060, 0.058, 0.056, 0.058,  # 12-17
            0.064, 0.070, 0.072, 0.062, 0.045, 0.026,  # 18-23
        ]
    )
    hour_probs /= hour_probs.sum()

    days = rng.integers(0, 21, size=n_sessions)
    hours = rng.choice(np.arange(24), size=n_sessions, p=hour_probs)
    mins_secs = rng.integers(0, 3600, size=n_sessions)
    session_ts = (
        start_ts
        + pd.to_timedelta(days, unit="D")
        + pd.to_timedelta(hours, unit="h")
        + pd.to_timedelta(mins_secs, unit="s")
    )

    landing_cohort = rng.choice(LANDING_COHORTS, size=n_sessions, p=LANDING_WEIGHTS)
    device_type = rng.choice(DEVICES, size=n_sessions, p=DEVICE_WEIGHTS)
    time_of_day = _hour_to_time_bucket(hours)

    # Funnel progression probabilities calibrated for realistic e-commerce behavior
    # 1) Product View (~68%)
    p_view = np.full(n_sessions, 0.675)
    p_view += np.where(landing_cohort == "Search / SEM", 0.055, 0.0)
    p_view += np.where(landing_cohort == "Email Campaign", 0.045, 0.0)
    p_view += np.where(landing_cohort == "Paid Social", -0.065, 0.0)
    p_view += np.where(s_user_type == "Returning", 0.035, 0.0)
    p_view += np.where(device_type == "Desktop", 0.030, 0.0)
    viewed = (rng.random(n_sessions) < np.clip(p_view, 0.05, 0.95)).astype(int)

    # 2) Add to Cart (~24% given product view)
    p_cart = np.full(n_sessions, 0.235)
    p_cart += np.where(s_user_type == "Returning", 0.040, 0.0)
    p_cart += np.where(landing_cohort == "Email Campaign", 0.035, 0.0)
    p_cart += np.where(landing_cohort == "Paid Social", -0.045, 0.0)
    p_cart += np.where(time_of_day == "Evening (18-24)", 0.015, 0.0)
    p_cart += np.where(time_of_day == "Late Night (00-06)", -0.025, 0.0)
    added_to_cart = (
        (viewed == 1) & (rng.random(n_sessions) < np.clip(p_cart, 0.05, 0.95))
    ).astype(int)

    # 3) Checkout Start (~42% given add_to_cart)
    # Express Checkout Drawer makes opening checkout slightly easier (+0.6 pp absolute)
    p_checkout = np.full(n_sessions, 0.415)
    p_checkout += np.where(device_type == "Desktop", 0.045, 0.0)
    p_checkout += np.where(s_user_type == "Returning", 0.050, 0.0)
    p_checkout += np.where(s_variant == "treatment", 0.007, 0.0)
    started_checkout = (
        (added_to_cart == 1)
        & (rng.random(n_sessions) < np.clip(p_checkout, 0.05, 0.95))
    ).astype(int)

    # 4) Purchase (~49% given checkout_start)
    # Express Drawer shows slight checkout-start bump, partially offset by confirmation hesitation
    # Netting to a modest ~+1.2% to +1.8% overall relative shift (statistically insignificant).
    p_purchase = np.full(n_sessions, 0.492)
    p_purchase += np.where(s_user_type == "Returning", 0.042, 0.0)
    p_purchase += np.where(device_type == "Desktop", 0.030, 0.0)
    p_purchase += np.where(
        (s_variant == "treatment") & (s_user_type == "New"), -0.004, 0.0
    )
    p_purchase += np.where(
        (s_variant == "treatment") & (s_user_type == "Returning"), 0.005, 0.0
    )
    purchased = (
        (started_checkout == 1)
        & (rng.random(n_sessions) < np.clip(p_purchase, 0.05, 0.95))
    ).astype(int)

    # Order value (lognormal around ~$78 median, $92 mean) for converted sessions
    aov = np.round(rng.lognormal(mean=4.36, sigma=0.48, size=n_sessions), 2)
    order_value = np.where(purchased == 1, np.clip(aov, 12.0, 850.0), 0.0)

    sessions_df = pd.DataFrame(
        {
            "session_id": [f"sess_{i:08d}" for i in range(1, n_sessions + 1)],
            "user_id": s_user_ids,
            "experiment_id": cfg.experiment_id,
            "exposed_variant": s_variant,
            "session_start_ts": session_ts.strftime("%Y-%m-%d %H:%M:%S"),
            "landing_cohort": landing_cohort,
            "user_type": s_user_type,
            "time_of_day": time_of_day,
            "device_type": device_type,
            "is_bot_or_qa": 0,
            "landed": 1,
            "viewed_product": viewed,
            "added_to_cart": added_to_cart,
            "started_checkout": started_checkout,
            "purchased": purchased,
            "order_value_usd": order_value,
        }
    )
    return assignments_df, sessions_df


def _inject_realistic_anomalies(
    rng: np.random.Generator,
    assignments_df: pd.DataFrame,
    sessions_df: pd.DataFrame,
    cfg: ExperimentConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Inject realistic telemetry bugs and exposure mismatches to audit."""
    next_sess_num = len(sessions_df) + 1
    next_user_num = len(assignments_df) + 1
    start_ts = pd.Timestamp(cfg.start_date)
    end_ts = pd.Timestamp(cfg.end_date)

    extra_sessions = []
    extra_assignments = []

    def make_rows(
        n: int,
        user_ids: np.ndarray,
        exposed: np.ndarray,
        ts_series: pd.DatetimeIndex,
        user_types: np.ndarray,
        is_bot: int = 0,
        purchase_rate: float = 0.032,
    ) -> pd.DataFrame:
        nonlocal next_sess_num
        s_ids = [f"sess_{i:08d}" for i in range(next_sess_num, next_sess_num + n)]
        next_sess_num += n
        cohorts = rng.choice(LANDING_COHORTS, size=n, p=LANDING_WEIGHTS)
        devices = rng.choice(DEVICES, size=n, p=DEVICE_WEIGHTS)
        hours = ts_series.hour.to_numpy()
        tod = _hour_to_time_bucket(hours)
        viewed = (rng.random(n) < 0.65).astype(int)
        carted = ((viewed == 1) & (rng.random(n) < 0.22)).astype(int)
        checkout = ((carted == 1) & (rng.random(n) < 0.42)).astype(int)
        purch = ((checkout == 1) & (rng.random(n) < (purchase_rate / 0.06))).astype(int)
        aov = np.where(
            purch == 1,
            np.round(np.clip(rng.lognormal(4.35, 0.45, size=n), 15.0, 600.0), 2),
            0.0,
        )
        return pd.DataFrame(
            {
                "session_id": s_ids,
                "user_id": user_ids,
                "experiment_id": cfg.experiment_id,
                "exposed_variant": exposed,
                "session_start_ts": ts_series.strftime("%Y-%m-%d %H:%M:%S"),
                "landing_cohort": cohorts,
                "user_type": user_types,
                "time_of_day": tod,
                "device_type": devices,
                "is_bot_or_qa": is_bot,
                "landed": 1,
                "viewed_product": viewed,
                "added_to_cart": carted,
                "started_checkout": checkout,
                "purchased": purch,
                "order_value_usd": aov,
            }
        )

    # 1. Edge-cache variant mismatches (exposed != assigned_variant) -> 2,600 sessions
    # Skewed toward treatment users getting stale control cache (causes raw SRM failure if uncleaned)
    n_mismatch = 2600
    n_treat_to_ctrl = 2250
    n_ctrl_to_treat = n_mismatch - n_treat_to_ctrl
    mismatch_users_t = np.array(
        [f"usr_{i:07d}" for i in range(next_user_num, next_user_num + n_treat_to_ctrl)]
    )
    next_user_num += n_treat_to_ctrl
    mismatch_users_c = np.array(
        [f"usr_{i:07d}" for i in range(next_user_num, next_user_num + n_ctrl_to_treat)]
    )
    next_user_num += n_ctrl_to_treat

    m_users = np.concatenate([mismatch_users_t, mismatch_users_c])
    m_assigned = np.array(["treatment"] * n_treat_to_ctrl + ["control"] * n_ctrl_to_treat)
    m_exposed = np.array(["control"] * n_treat_to_ctrl + ["treatment"] * n_ctrl_to_treat)
    m_utypes = rng.choice(["New", "Returning"], size=n_mismatch, p=[0.60, 0.40])
    m_ts = start_ts + pd.to_timedelta(
        rng.integers(0, 21 * 86400 - 60, size=n_mismatch), unit="s"
    )
    extra_assignments.append(
        pd.DataFrame(
            {
                "user_id": m_users,
                "experiment_id": cfg.experiment_id,
                "assigned_variant": m_assigned,
                "assigned_at": (m_ts - pd.Timedelta(seconds=15)).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "user_type": m_utypes,
            }
        )
    )
    extra_sessions.append(
        make_rows(n_mismatch, m_users, m_exposed, m_ts, m_utypes, is_bot=0)
    )

    # 2. Cross-variant user contamination (users exposed to BOTH control and treatment) -> 620 users x 2 = 1,240 sessions
    n_cross_users = 620
    cross_users = np.array(
        [f"usr_{i:07d}" for i in range(next_user_num, next_user_num + n_cross_users)]
    )
    next_user_num += n_cross_users
    c_assigned = rng.choice(["control", "treatment"], size=n_cross_users, p=[0.5, 0.5])
    c_utypes = rng.choice(["New", "Returning"], size=n_cross_users, p=[0.45, 0.55])
    c_ts1 = start_ts + pd.to_timedelta(
        rng.integers(0, 10 * 86400, size=n_cross_users), unit="s"
    )
    c_ts2 = c_ts1 + pd.to_timedelta(
        rng.integers(3600, 8 * 86400, size=n_cross_users), unit="s"
    )
    extra_assignments.append(
        pd.DataFrame(
            {
                "user_id": cross_users,
                "experiment_id": cfg.experiment_id,
                "assigned_variant": c_assigned,
                "assigned_at": (c_ts1 - pd.Timedelta(seconds=10)).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "user_type": c_utypes,
            }
        )
    )
    # First session matches assigned, second flips due to cookie reset / alternate client
    c_flipped = np.where(c_assigned == "control", "treatment", "control")
    extra_sessions.append(
        make_rows(n_cross_users, cross_users, c_assigned, c_ts1, c_utypes, is_bot=0)
    )
    extra_sessions.append(
        make_rows(n_cross_users, cross_users, c_flipped, c_ts2, c_utypes, is_bot=0)
    )

    # 3. Out-of-window bleed (pre-launch QA/staging & post-experiment trailing events) -> 416 sessions
    n_oow = 416
    oow_users = np.array(
        [f"usr_{i:07d}" for i in range(next_user_num, next_user_num + n_oow)]
    )
    next_user_num += n_oow
    oow_assigned = rng.choice(["control", "treatment"], size=n_oow, p=[0.5, 0.5])
    oow_utypes = rng.choice(["New", "Returning"], size=n_oow, p=[0.5, 0.5])
    pre_ts = start_ts - pd.to_timedelta(rng.integers(60, 48 * 3600, size=n_oow // 2), unit="s")
    post_ts = end_ts + pd.to_timedelta(rng.integers(60, 24 * 3600, size=n_oow - n_oow // 2), unit="s")
    oow_ts = pd.DatetimeIndex(np.concatenate([pre_ts, post_ts]))
    extra_assignments.append(
        pd.DataFrame(
            {
                "user_id": oow_users,
                "experiment_id": cfg.experiment_id,
                "assigned_variant": oow_assigned,
                "assigned_at": oow_ts.strftime("%Y-%m-%d %H:%M:%S"),
                "user_type": oow_utypes,
            }
        )
    )
    extra_sessions.append(
        make_rows(n_oow, oow_users, oow_assigned, oow_ts, oow_utypes, is_bot=0)
    )

    # 4. Internal QA & headless bot traffic -> 1,038 sessions
    n_bots = 1038
    bot_users = np.array([f"bot_qa_{i:05d}" for i in range(1, n_bots + 1)])
    bot_assigned = rng.choice(["control", "treatment"], size=n_bots, p=[0.62, 0.38])
    bot_utypes = np.array(["New"] * n_bots)
    bot_ts = start_ts + pd.to_timedelta(
        rng.integers(0, 21 * 86400 - 60, size=n_bots), unit="s"
    )
    extra_assignments.append(
        pd.DataFrame(
            {
                "user_id": bot_users,
                "experiment_id": cfg.experiment_id,
                "assigned_variant": bot_assigned,
                "assigned_at": bot_ts.strftime("%Y-%m-%d %H:%M:%S"),
                "user_type": bot_utypes,
            }
        )
    )
    extra_sessions.append(
        make_rows(n_bots, bot_users, bot_assigned, bot_ts, bot_utypes, is_bot=1, purchase_rate=0.0)
    )

    # 5. Duplicate session_id telemetry retries -> 1,142 duplicate rows
    n_dupes = 1142
    dupe_idx = rng.choice(len(sessions_df), size=n_dupes, replace=False)
    dupe_rows = sessions_df.iloc[dupe_idx].copy()

    full_assignments = pd.concat([assignments_df, *extra_assignments], ignore_index=True)
    full_sessions = pd.concat(
        [sessions_df, *extra_sessions, dupe_rows], ignore_index=True
    )

    # Shuffle session row order to mimic realistic async log ingestion
    shuffle_order = rng.permutation(len(full_sessions))
    full_sessions = full_sessions.iloc[shuffle_order].reset_index(drop=True)

    return full_assignments, full_sessions


def generate_and_load_database(
    db_path: Path = DB_PATH,
    raw_dir: Path = RAW_DATA_DIR,
    sql_dir: Path = SQL_DIR,
    cfg: ExperimentConfig = DEFAULT_CONFIG,
) -> tuple[int, int]:
    rng = np.random.default_rng(cfg.random_seed)
    logger.info("Generating clean core telemetry (target=%d)...", cfg.base_clean_target_sessions)
    assignments_df, sessions_df = _generate_clean_core(rng, cfg)
    assignments_df, sessions_df = _inject_realistic_anomalies(
        rng, assignments_df, sessions_df, cfg
    )

    raw_dir.mkdir(parents=True, exist_ok=True)
    assignments_csv = raw_dir / "experiment_assignments.csv"
    sessions_csv = raw_dir / "session_events.csv"
    assignments_df.to_csv(assignments_csv, index=False)
    sessions_df.to_csv(sessions_csv, index=False)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    schema_sql = (sql_dir / "01_schema.sql").read_text(encoding="utf-8")
    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema_sql)
        assignments_df.to_sql("experiment_assignments", conn, if_exists="append", index=False)
        sessions_df.to_sql("session_events", conn, if_exists="append", index=False)
        conn.commit()

    logger.info(
        "Populated SQLite DB %s: %d assignments, %d raw session rows.",
        db_path.name,
        len(assignments_df),
        len(sessions_df),
    )
    return len(assignments_df), len(sessions_df)
