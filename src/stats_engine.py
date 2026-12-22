from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportion_effectsize,
    proportions_ztest,
)
from statsmodels.stats.weightstats import ttest_ind

from src.config import DEFAULT_CONFIG, ExperimentConfig


@dataclass(frozen=True)
class SRMResult:
    label: str
    control_count: int
    treatment_count: int
    total_count: int
    control_share: float
    treatment_share: float
    chi2_stat: float
    p_value: float
    srm_detected: bool


@dataclass(frozen=True)
class TwoProportionResult:
    metric_name: str
    control_n: int
    control_conv: int
    control_rate: float
    treatment_n: int
    treatment_conv: int
    treatment_rate: float
    abs_diff: float
    rel_lift: float
    z_stat: float
    p_value: float
    ci_low_wald: float
    ci_high_wald: float
    is_significant: bool


@dataclass(frozen=True)
class BootstrapResult:
    iterations: int
    abs_diff_mean: float
    abs_diff_ci_low: float
    abs_diff_ci_high: float
    rel_lift_mean: float
    rel_lift_ci_low: float
    rel_lift_ci_high: float
    quantiles_abs_diff: dict[str, float]


@dataclass(frozen=True)
class PowerResult:
    baseline_rate: float
    target_rel_mde: float
    target_abs_mde: float
    alpha: float
    target_power: float
    required_n_per_arm: int
    observed_n_control: int
    observed_n_treatment: int
    achieved_power_at_target_mde: float
    achieved_mde_abs_at_80pct: float
    achieved_mde_rel_at_80pct: float


def run_srm_test(
    control_count: int,
    treatment_count: int,
    expected_control_share: float = 0.50,
    srm_alpha: float = 0.01,
    label: str = "Overall",
) -> SRMResult:
    total = control_count + treatment_count
    expected = np.array(
        [total * expected_control_share, total * (1.0 - expected_control_share)],
        dtype=float,
    )
    observed = np.array([control_count, treatment_count], dtype=float)
    chi2_stat, p_val = stats.chisquare(f_obs=observed, f_exp=expected)

    return SRMResult(
        label=label,
        control_count=int(control_count),
        treatment_count=int(treatment_count),
        total_count=int(total),
        control_share=control_count / total if total else 0.0,
        treatment_share=treatment_count / total if total else 0.0,
        chi2_stat=float(chi2_stat),
        p_value=float(p_val),
        srm_detected=bool(p_val < srm_alpha),
    )


def run_two_proportion_ztest(
    control_conv: int,
    control_n: int,
    treatment_conv: int,
    treatment_n: int,
    metric_name: str,
    alpha: float = 0.05,
) -> TwoProportionResult:
    # statsmodels compares group[0] - group[1]; pass treatment first for (treatment - control)
    counts = np.array([treatment_conv, control_conv], dtype=float)
    nobs = np.array([treatment_n, control_n], dtype=float)

    z_stat, p_value = proportions_ztest(counts, nobs, alternative="two-sided")
    ci_low, ci_high = confint_proportions_2indep(
        count1=treatment_conv,
        nobs1=treatment_n,
        count2=control_conv,
        nobs2=control_n,
        method="wald",
        alpha=alpha,
    )

    p_c = control_conv / control_n
    p_t = treatment_conv / treatment_n
    abs_diff = p_t - p_c
    rel_lift = (abs_diff / p_c) if p_c > 0 else 0.0

    return TwoProportionResult(
        metric_name=metric_name,
        control_n=int(control_n),
        control_conv=int(control_conv),
        control_rate=float(p_c),
        treatment_n=int(treatment_n),
        treatment_conv=int(treatment_conv),
        treatment_rate=float(p_t),
        abs_diff=float(abs_diff),
        rel_lift=float(rel_lift),
        z_stat=float(z_stat),
        p_value=float(p_value),
        ci_low_wald=float(ci_low),
        ci_high_wald=float(ci_high),
        is_significant=bool(p_value < alpha),
    )


def run_bootstrap_ci(
    control_outcomes: np.ndarray,
    treatment_outcomes: np.ndarray,
    iterations: int = 2000,
    alpha: float = 0.05,
    seed: int = 20261102,
) -> BootstrapResult:
    rng = np.random.default_rng(seed)
    n_c = len(control_outcomes)
    n_t = len(treatment_outcomes)

    # Chunked binomial shortcut equivalent to exact multinomial resampling of binary {0,1}
    # outcomes: sum of n draws with replacement from binary vector ~ Binomial(n, p_hat).
    # Using Binomial(n, p_hat) is mathematically identical to IID bootstrap of binary
    # {0,1} indicators and executes in milliseconds even for 290k+ rows!
    p_c_hat = float(control_outcomes.mean())
    p_t_hat = float(treatment_outcomes.mean())

    boot_c = rng.binomial(n=n_c, p=p_c_hat, size=iterations) / n_c
    boot_t = rng.binomial(n=n_t, p=p_t_hat, size=iterations) / n_t

    abs_diffs = boot_t - boot_c
    rel_lifts = (boot_t - boot_c) / boot_c

    low_q = 100.0 * (alpha / 2.0)
    high_q = 100.0 * (1.0 - alpha / 2.0)

    q_vals = np.percentile(abs_diffs, [2.5, 25.0, 50.0, 75.0, 97.5])
    rel_low, rel_high = np.percentile(rel_lifts, [low_q, high_q])

    return BootstrapResult(
        iterations=iterations,
        abs_diff_mean=float(abs_diffs.mean()),
        abs_diff_ci_low=float(q_vals[0]),
        abs_diff_ci_high=float(q_vals[4]),
        rel_lift_mean=float(rel_lifts.mean()),
        rel_lift_ci_low=float(rel_low),
        rel_lift_ci_high=float(rel_high),
        quantiles_abs_diff={
            "p2.5": float(q_vals[0]),
            "p25": float(q_vals[1]),
            "p50": float(q_vals[2]),
            "p75": float(q_vals[3]),
            "p97.5": float(q_vals[4]),
        },
    )


def run_power_analysis(
    baseline_rate: float,
    n_control: int,
    n_treatment: int,
    target_rel_mde: float = 0.055,
    alpha: float = 0.05,
    target_power: float = 0.80,
) -> tuple[PowerResult, pd.DataFrame]:
    power_calc = NormalIndPower()
    target_abs_mde = baseline_rate * target_rel_mde
    target_treat_rate = baseline_rate + target_abs_mde
    h_target = abs(proportion_effectsize(target_treat_rate, baseline_rate))

    req_n = int(
        np.ceil(
            power_calc.solve_power(
                effect_size=h_target,
                power=target_power,
                alpha=alpha,
                ratio=1.0,
                alternative="two-sided",
            )
        )
    )

    ratio = n_treatment / n_control
    achieved_power = float(
        power_calc.power(
            effect_size=h_target,
            nobs1=n_control,
            alpha=alpha,
            ratio=ratio,
            alternative="two-sided",
        )
    )

    # Solve exact Cohen's h detectable at 80% power with observed n_control
    detectable_h = float(
        power_calc.solve_power(
            nobs1=n_control,
            power=target_power,
            alpha=alpha,
            ratio=ratio,
            alternative="two-sided",
        )
    )
    # Invert Cohen's h = 2*arcsin(sqrt(p2)) - 2*arcsin(sqrt(p1))
    p2_detectable = float(np.sin(np.arcsin(np.sqrt(baseline_rate)) + detectable_h / 2.0) ** 2)
    mde_abs_80 = p2_detectable - baseline_rate
    mde_rel_80 = mde_abs_80 / baseline_rate

    summary = PowerResult(
        baseline_rate=float(baseline_rate),
        target_rel_mde=float(target_rel_mde),
        target_abs_mde=float(target_abs_mde),
        alpha=float(alpha),
        target_power=float(target_power),
        required_n_per_arm=req_n,
        observed_n_control=int(n_control),
        observed_n_treatment=int(n_treatment),
        achieved_power_at_target_mde=achieved_power,
        achieved_mde_abs_at_80pct=float(mde_abs_80),
        achieved_mde_rel_at_80pct=float(mde_rel_80),
    )

    # Sensitivity curve across candidate relative lift thresholds
    rows = []
    for rel in [0.02, 0.03, 0.04, 0.055, 0.075, 0.10, 0.15]:
        abs_lift = baseline_rate * rel
        h_val = abs(proportion_effectsize(baseline_rate + abs_lift, baseline_rate))
        n_req = int(
            np.ceil(
                power_calc.solve_power(
                    effect_size=h_val,
                    power=target_power,
                    alpha=alpha,
                    ratio=1.0,
                    alternative="two-sided",
                )
            )
        )
        pwr = float(
            power_calc.power(
                effect_size=h_val,
                nobs1=n_control,
                alpha=alpha,
                ratio=ratio,
                alternative="two-sided",
            )
        )
        rows.append(
            {
                "relative_mde": rel,
                "absolute_mde": abs_lift,
                "treatment_rate_target": baseline_rate + abs_lift,
                "cohens_h": h_val,
                "required_n_per_arm": n_req,
                "total_required_sessions": n_req * 2,
                "achieved_power_with_sample": pwr,
                "adequately_powered": pwr >= target_power,
            }
        )

    return summary, pd.DataFrame(rows)


def compute_funnel_and_segments(
    clean_df: pd.DataFrame,
    cfg: ExperimentConfig = DEFAULT_CONFIG,
) -> dict[str, object]:
    ctrl = clean_df[clean_df["variant"] == "control"]
    treat = clean_df[clean_df["variant"] == "treatment"]

    n_c, n_t = len(ctrl), len(treat)

    # 1. Clean SRM
    clean_srm = run_srm_test(
        n_c, n_t, cfg.expected_control_share, cfg.srm_alpha, label="Clean Audited Overall"
    )

    # 2. Primary Conversion Z-test & Bootstrap CI
    primary_z = run_two_proportion_ztest(
        int(ctrl["purchased"].sum()),
        n_c,
        int(treat["purchased"].sum()),
        n_t,
        metric_name="Overall Conversion Rate (Landed -> Purchase)",
        alpha=cfg.alpha,
    )
    bootstrap = run_bootstrap_ci(
        ctrl["purchased"].to_numpy(dtype=int),
        treat["purchased"].to_numpy(dtype=int),
        iterations=cfg.bootstrap_iterations,
        alpha=cfg.alpha,
        seed=cfg.random_seed,
    )

    # 3. Power Analysis
    power_summary, power_curve_df = run_power_analysis(
        baseline_rate=primary_z.control_rate,
        n_control=n_c,
        n_treatment=n_t,
        target_rel_mde=cfg.target_relative_mde,
        alpha=cfg.alpha,
        target_power=cfg.target_power,
    )

    # 4. Funnel stage-by-stage tests (cumulative from Landed + step-to-step)
    stage_defs = [
        ("Product View", "landed", "viewed_product"),
        ("Add to Cart", "viewed_product", "added_to_cart"),
        ("Checkout Start", "added_to_cart", "started_checkout"),
        ("Purchase", "started_checkout", "purchased"),
    ]
    funnel_rows = []
    for stage_label, prev_col, curr_col in stage_defs:
        c_denom = int(ctrl[prev_col].sum())
        c_num = int(ctrl[curr_col].sum())
        t_denom = int(treat[prev_col].sum())
        t_num = int(treat[curr_col].sum())

        step_res = run_two_proportion_ztest(
            c_num, c_denom, t_num, t_denom, metric_name=f"{stage_label} (Step)", alpha=cfg.alpha
        )
        cum_res = run_two_proportion_ztest(
            c_num, n_c, t_num, n_t, metric_name=f"{stage_label} (Cumul.)", alpha=cfg.alpha
        )
        funnel_rows.append(
            {
                "stage": stage_label,
                "control_count": c_num,
                "treatment_count": t_num,
                "control_cum_rate": cum_res.control_rate,
                "treatment_cum_rate": cum_res.treatment_rate,
                "control_step_rate": step_res.control_rate,
                "treatment_step_rate": step_res.treatment_rate,
                "step_abs_diff": step_res.abs_diff,
                "step_rel_lift": step_res.rel_lift,
                "step_z_stat": step_res.z_stat,
                "step_p_value": step_res.p_value,
            }
        )
    funnel_df = pd.DataFrame(funnel_rows)

    # 5. Revenue per Session & AOV diagnostics
    rps_tstat, rps_pval, _ = ttest_ind(
        treat["order_value_usd"].to_numpy(),
        ctrl["order_value_usd"].to_numpy(),
        usevar="unequal",
    )
    ctrl_buyers = ctrl.loc[ctrl["purchased"] == 1, "order_value_usd"].to_numpy()
    treat_buyers = treat.loc[treat["purchased"] == 1, "order_value_usd"].to_numpy()
    aov_tstat, aov_pval, _ = ttest_ind(treat_buyers, ctrl_buyers, usevar="unequal")

    monetization = {
        "control_rps": float(ctrl["order_value_usd"].mean()),
        "treatment_rps": float(treat["order_value_usd"].mean()),
        "rps_p_value": float(rps_pval),
        "control_aov": float(ctrl_buyers.mean()),
        "treatment_aov": float(treat_buyers.mean()),
        "aov_p_value": float(aov_pval),
        "control_total_rev": float(ctrl["order_value_usd"].sum()),
        "treatment_total_rev": float(treat["order_value_usd"].sum()),
    }

    # 6. Multi-segment breakdown with SRM + Holm-Bonferroni correction
    segment_specs = [
        (
            "landing_cohort",
            ["Homepage", "Search / SEM", "Paid Social", "Email Campaign", "Direct / Organic"],
        ),
        ("user_type", ["New", "Returning"]),
        (
            "time_of_day",
            ["Morning (06-12)", "Afternoon (12-18)", "Evening (18-24)", "Late Night (00-06)"],
        ),
    ]

    segment_tables: dict[str, pd.DataFrame] = {}
    all_segment_rows = []
    for dim, order in segment_specs:
        rows = []
        for seg_val in order:
            sub = clean_df[clean_df[dim] == seg_val]
            sc = sub[sub["variant"] == "control"]
            st = sub[sub["variant"] == "treatment"]
            srm_seg = run_srm_test(
                len(sc), len(st), cfg.expected_control_share, cfg.srm_alpha, label=seg_val
            )
            z_seg = run_two_proportion_ztest(
                int(sc["purchased"].sum()),
                len(sc),
                int(st["purchased"].sum()),
                len(st),
                metric_name=f"{dim}={seg_val}",
                alpha=cfg.alpha,
            )
            row = {
                "dimension": dim,
                "segment": seg_val,
                "control_sessions": len(sc),
                "treatment_sessions": len(st),
                "control_views": int(sc["viewed_product"].sum()),
                "treatment_views": int(st["viewed_product"].sum()),
                "control_carts": int(sc["added_to_cart"].sum()),
                "treatment_carts": int(st["added_to_cart"].sum()),
                "control_checkouts": int(sc["started_checkout"].sum()),
                "treatment_checkouts": int(st["started_checkout"].sum()),
                "control_purchases": int(sc["purchased"].sum()),
                "treatment_purchases": int(st["purchased"].sum()),
                "control_cr": z_seg.control_rate,
                "treatment_cr": z_seg.treatment_rate,
                "abs_diff": z_seg.abs_diff,
                "rel_lift": z_seg.rel_lift,
                "z_stat": z_seg.z_stat,
                "p_value": z_seg.p_value,
                "ci_low": z_seg.ci_low_wald,
                "ci_high": z_seg.ci_high_wald,
                "srm_p_value": srm_seg.p_value,
                "srm_status": "FAIL" if srm_seg.srm_detected else "PASS",
            }
            rows.append(row)
            all_segment_rows.append(row)
        segment_tables[dim] = pd.DataFrame(rows)

    # Apply Holm-Bonferroni correction across all 11 segment tests
    raw_pvals = [r["p_value"] for r in all_segment_rows]
    reject_holm, adj_pvals, _, _ = multipletests(raw_pvals, alpha=cfg.alpha, method="holm")
    for row, adj_p, rej in zip(all_segment_rows, adj_pvals, reject_holm):
        row["p_value_holm"] = float(adj_p)
        row["significant_holm"] = bool(rej)

    # Re-create DataFrames with adjusted p-values included
    for dim in segment_tables:
        segment_tables[dim] = pd.DataFrame(
            [r for r in all_segment_rows if r["dimension"] == dim]
        )

    return {
        "clean_srm": clean_srm,
        "primary_z": primary_z,
        "bootstrap": bootstrap,
        "power_summary": power_summary,
        "power_curve": power_curve_df,
        "funnel_df": funnel_df,
        "monetization": monetization,
        "segment_tables": segment_tables,
    }
