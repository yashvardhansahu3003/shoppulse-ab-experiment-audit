-- Multi-Segment Conversion Funnel Aggregation Views

DROP VIEW IF EXISTS v_overall_funnel;
CREATE VIEW v_overall_funnel AS
SELECT
    variant,
    COUNT(*) AS sessions,
    COUNT(DISTINCT user_id) AS unique_users,
    SUM(landed) AS landed_sessions,
    SUM(viewed_product) AS product_view_sessions,
    SUM(added_to_cart) AS add_to_cart_sessions,
    SUM(started_checkout) AS checkout_start_sessions,
    SUM(purchased) AS purchased_sessions,
    ROUND(SUM(order_value_usd), 2) AS total_revenue_usd
FROM clean_experiment_sessions
GROUP BY variant;

DROP VIEW IF EXISTS v_segment_funnel;
CREATE VIEW v_segment_funnel AS
SELECT
    'landing_cohort' AS segment_dimension,
    landing_cohort AS segment_value,
    variant,
    COUNT(*) AS sessions,
    SUM(viewed_product) AS product_views,
    SUM(added_to_cart) AS add_to_carts,
    SUM(started_checkout) AS checkout_starts,
    SUM(purchased) AS purchases,
    ROUND(SUM(order_value_usd), 2) AS revenue_usd
FROM clean_experiment_sessions
GROUP BY landing_cohort, variant

UNION ALL

SELECT
    'user_type' AS segment_dimension,
    user_type AS segment_value,
    variant,
    COUNT(*) AS sessions,
    SUM(viewed_product) AS product_views,
    SUM(added_to_cart) AS add_to_carts,
    SUM(started_checkout) AS checkout_starts,
    SUM(purchased) AS purchases,
    ROUND(SUM(order_value_usd), 2) AS revenue_usd
FROM clean_experiment_sessions
GROUP BY user_type, variant

UNION ALL

SELECT
    'time_of_day' AS segment_dimension,
    time_of_day AS segment_value,
    variant,
    COUNT(*) AS sessions,
    SUM(viewed_product) AS product_views,
    SUM(added_to_cart) AS add_to_carts,
    SUM(started_checkout) AS checkout_starts,
    SUM(purchased) AS purchases,
    ROUND(SUM(order_value_usd), 2) AS revenue_usd
FROM clean_experiment_sessions
GROUP BY time_of_day, variant;
