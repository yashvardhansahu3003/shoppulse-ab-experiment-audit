from __future__ import annotations

import numpy as np

from src.stats_engine import (
    run_bootstrap_ci,
    run_power_analysis,
    run_srm_test,
    run_two_proportion_ztest,
)


def test_srm_pass_and_fail() -> None:
    pass_res = run_srm_test(control_count=50120, treatment_count=49880, srm_alpha=0.01)
    assert not pass_res.srm_detected
    assert pass_res.p_value > 0.10

    fail_res = run_srm_test(control_count=51200, treatment_count=48800, srm_alpha=0.01)
    assert fail_res.srm_detected
    assert fail_res.p_value < 0.001


def test_two_proportion_ztest_null_and_significant() -> None:
    null_res = run_two_proportion_ztest(
        control_conv=4300,
        control_n=100000,
        treatment_conv=4360,
        treatment_n=100000,
        metric_name="Null",
    )
    assert not null_res.is_significant
    assert null_res.p_value > 0.10
    assert null_res.ci_low_wald < 0 < null_res.ci_high_wald

    sig_res = run_two_proportion_ztest(
        control_conv=4300,
        control_n=100000,
        treatment_conv=4700,
        treatment_n=100000,
        metric_name="Significant",
    )
    assert sig_res.is_significant
    assert sig_res.p_value < 0.001
    assert sig_res.abs_diff > 0


def test_bootstrap_ci_reproducible_and_centered() -> None:
    rng = np.random.default_rng(42)
    c = (rng.random(50000) < 0.04).astype(int)
    t = (rng.random(50000) < 0.04).astype(int)

    b1 = run_bootstrap_ci(c, t, iterations=1000, seed=123)
    b2 = run_bootstrap_ci(c, t, iterations=1000, seed=123)

    assert b1.abs_diff_ci_low == b2.abs_diff_ci_low
    assert b1.abs_diff_ci_high == b2.abs_diff_ci_high
    assert b1.abs_diff_ci_low < b1.abs_diff_mean < b1.abs_diff_ci_high


def test_power_analysis_matches_sample_size_intuition() -> None:
    pwr, curve = run_power_analysis(
        baseline_rate=0.043,
        n_control=145000,
        n_treatment=145000,
        target_rel_mde=0.055,
    )
    assert pwr.achieved_power_at_target_mde > 0.85
    assert pwr.required_n_per_arm < 145000
    assert len(curve) == 7
