-- Exposure Integrity & Telemetry Audit Pipeline
-- Removes duplicate beacons, bot/QA sessions, out-of-window events,
-- assignment-vs-exposure mismatches, and cross-variant contaminated users.

DROP TABLE IF EXISTS audit_attrition_summary;
DROP TABLE IF EXISTS clean_experiment_sessions;

CREATE TABLE clean_experiment_sessions AS
WITH deduped_sessions AS (
    SELECT
        session_id,
        user_id,
        experiment_id,
        exposed_variant,
        session_start_ts,
        landing_cohort,
        user_type,
        time_of_day,
        device_type,
        is_bot_or_qa,
        landed,
        viewed_product,
        added_to_cart,
        started_checkout,
        purchased,
        order_value_usd,
        ROW_NUMBER() OVER (
            PARTITION BY session_id
            ORDER BY session_start_ts ASC, rowid ASC
        ) AS rn
    FROM session_events
    WHERE experiment_id = 'exp_2026_11_express_checkout'
),
unique_sessions AS (
    SELECT *
    FROM deduped_sessions
    WHERE rn = 1
),
non_bot_in_window AS (
    SELECT s.*, a.assigned_variant, a.assigned_at
    FROM unique_sessions s
    INNER JOIN experiment_assignments a
        ON s.user_id = a.user_id
       AND s.experiment_id = a.experiment_id
    WHERE s.is_bot_or_qa = 0
      AND s.session_start_ts >= '2026-11-02 00:00:00'
      AND s.session_start_ts <= '2026-11-22 23:59:59'
),
user_variant_counts AS (
    SELECT
        user_id,
        COUNT(DISTINCT exposed_variant) AS distinct_exposed_variants
    FROM non_bot_in_window
    GROUP BY user_id
)
SELECT
    n.session_id,
    n.user_id,
    n.experiment_id,
    n.assigned_variant AS variant,
    n.session_start_ts,
    n.landing_cohort,
    n.user_type,
    n.time_of_day,
    n.device_type,
    n.landed,
    n.viewed_product,
    n.added_to_cart,
    n.started_checkout,
    n.purchased,
    n.order_value_usd
FROM non_bot_in_window n
INNER JOIN user_variant_counts uvc
    ON n.user_id = uvc.user_id
WHERE n.exposed_variant = n.assigned_variant
  AND uvc.distinct_exposed_variants = 1;

CREATE INDEX idx_clean_variant ON clean_experiment_sessions (variant);
CREATE INDEX idx_clean_segments ON clean_experiment_sessions (landing_cohort, user_type, time_of_day);

-- Record step-by-step audit attrition counts for transparency & reporting
CREATE TABLE audit_attrition_summary AS
WITH deduped AS (
    SELECT
        session_id,
        user_id,
        experiment_id,
        exposed_variant,
        session_start_ts,
        is_bot_or_qa,
        ROW_NUMBER() OVER (PARTITION BY session_id ORDER BY session_start_ts ASC, rowid ASC) AS rn
    FROM session_events
    WHERE experiment_id = 'exp_2026_11_express_checkout'
),
unique_s AS (
    SELECT * FROM deduped WHERE rn = 1
),
human_s AS (
    SELECT * FROM unique_s WHERE is_bot_or_qa = 0
),
in_window_s AS (
    SELECT h.*, a.assigned_variant
    FROM human_s h
    INNER JOIN experiment_assignments a
        ON h.user_id = a.user_id AND h.experiment_id = a.experiment_id
    WHERE h.session_start_ts >= '2026-11-02 00:00:00'
      AND h.session_start_ts <= '2026-11-22 23:59:59'
),
cross_users AS (
    SELECT user_id
    FROM in_window_s
    GROUP BY user_id
    HAVING COUNT(DISTINCT exposed_variant) > 1
)
SELECT 1 AS step_order, 'raw_session_events' AS audit_stage,
       COUNT(*) AS session_count
FROM session_events
UNION ALL
SELECT 2, 'duplicate_beacons_removed',
       (SELECT COUNT(*) FROM deduped WHERE rn > 1)
UNION ALL
SELECT 3, 'bot_and_qa_removed',
       (SELECT COUNT(*) FROM unique_s WHERE is_bot_or_qa = 1)
UNION ALL
SELECT 4, 'out_of_window_removed',
       (SELECT COUNT(*) FROM human_s
        WHERE session_start_ts < '2026-11-02 00:00:00'
           OR session_start_ts > '2026-11-22 23:59:59')
UNION ALL
SELECT 5, 'assignment_mismatch_removed',
       (SELECT COUNT(*) FROM in_window_s
        WHERE exposed_variant != assigned_variant
          AND user_id NOT IN (SELECT user_id FROM cross_users))
UNION ALL
SELECT 6, 'cross_variant_user_sessions_removed',
       (SELECT COUNT(*) FROM in_window_s
        WHERE user_id IN (SELECT user_id FROM cross_users))
UNION ALL
SELECT 7, 'clean_audited_sessions',
       (SELECT COUNT(*) FROM clean_experiment_sessions);
