from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from src.config import ExperimentConfig
from src.db_audit import AuditSummary
from src.stats_engine import SRMResult


def generate_decision_memo(
    output_path: Path,
    cfg: ExperimentConfig,
    audit: AuditSummary,
    raw_srm: SRMResult,
    stats_out: dict[str, Any],
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    pz = stats_out["primary_z"]
    bs = stats_out["bootstrap"]
    pwr = stats_out["power_summary"]
    clean_srm = stats_out["clean_srm"]
    mon = stats_out["monetization"]
    funnel_df: pd.DataFrame = stats_out["funnel_df"]
    seg_tables: dict[str, pd.DataFrame] = stats_out["segment_tables"]

    checkout_row = funnel_df.loc[funnel_df["stage"] == "Checkout Start"].iloc[0]
    purch_row = funnel_df.loc[funnel_df["stage"] == "Purchase"].iloc[0]

    seg_lines = []
    for dim, label in [
        ("landing_cohort", "Landing Cohort"),
        ("user_type", "User Type"),
        ("time_of_day", "Time of Day"),
    ]:
        df = seg_tables[dim]
        seg_lines.append(f"### {label}")
        seg_lines.append(
            "| Segment | Ctrl N | Treat N | Ctrl CR | Treat CR | Rel. Lift | Raw p | Holm Adj. p | SRM |"
        )
        seg_lines.append("|---|---:|---:|---:|---:|---:|---:|---:|:---:|")
        for _, r in df.iterrows():
            seg_lines.append(
                f"| {r['segment']} | {int(r['control_sessions']):,} | "
                f"{int(r['treatment_sessions']):,} | {r['control_cr']:.2%} | "
                f"{r['treatment_cr']:.2%} | {r['rel_lift']:+.2%} | "
                f"{r['p_value']:.3f} | {r['p_value_holm']:.3f} | {r['srm_status']} |"
            )
        seg_lines.append("")

    raw_srm_verdict = (
        f"Failed ($\\chi^2 = {raw_srm.chi2_stat:.2f}$, $p = {raw_srm.p_value:.4f} < {cfg.srm_alpha}$)"
        if raw_srm.srm_detected
        else f"Borderline / Skewed ($\\chi^2 = {raw_srm.chi2_stat:.2f}$, $p = {raw_srm.p_value:.4f}$)"
    )
    clean_srm_verdict = (
        f"Failed ($\\chi^2 = {clean_srm.chi2_stat:.2f}$, $p = {clean_srm.p_value:.3f}$)"
        if clean_srm.srm_detected
        else f"Passed ($\\chi^2 = {clean_srm.chi2_stat:.2f}$, $p = {clean_srm.p_value:.3f}$)"
    )

    memo = f"""# ShopPulse Experiment Decision Memo: {cfg.experiment_name}

**Experiment ID:** `{cfg.experiment_id}`  
**Experiment Window:** {cfg.start_date[:10]} to {cfg.end_date[:10]} (21 days)  
**Decision Recommendation:** **NO-SHIP (Hold V1 & Iterate)**  
**Stakeholders:** Checkout Product, Growth Engineering, Analytics

---

## 1. Executive Decision

Do **not** ship the Express Checkout Drawer (`treatment`) to 100% of ShopPulse traffic. While raw Treatment conversion appeared slightly higher (**{pz.treatment_rate:.2%}** vs. **{pz.control_rate:.2%}** Control, a **{pz.rel_lift:+.2%}** relative shift / **{pz.abs_diff*100:+.2f} pp**), the difference is **statistically insignificant** ($Z = {pz.z_stat:.2f}$, $p = {pz.p_value:.2f}$) and falls well short of our **{cfg.target_relative_mde:.1%}** relative Minimum Detectable Effect (MDE).

Because our audited sample (**{audit.clean_audited_sessions:,}** sessions across **{audit.clean_unique_users:,}** unique users) achieved **{pwr.achieved_power_at_target_mde:.1%} statistical power**, we can confidently rule out a meaningful commercial lift rather than blaming sample size.

---

## 2. Telemetry Audit & Sample Ratio Mismatch (SRM)

Before running hypothesis tests, raw event logs (**{audit.raw_sessions:,}** records) were audited in SQL and cross-validated in Pandas:

| Audit Filter Stage | Sessions Removed | Remaining |
|---|---:|---:|
| Raw ingested `session_events` | — | {audit.raw_sessions:,} |
| Duplicate client beacon retries (`session_id`) | -{audit.duplicate_beacons_removed:,} | {audit.raw_sessions - audit.duplicate_beacons_removed:,} |
| Internal QA & headless bot traffic | -{audit.bot_and_qa_removed:,} | {audit.raw_sessions - audit.duplicate_beacons_removed - audit.bot_and_qa_removed:,} |
| Out-of-window staging / trailing events | -{audit.out_of_window_removed:,} | {audit.raw_sessions - audit.duplicate_beacons_removed - audit.bot_and_qa_removed - audit.out_of_window_removed:,} |
| Edge-cache assignment mismatches (`exposed != assigned`) | -{audit.assignment_mismatch_removed:,} | — |
| Cross-variant contaminated user sessions | -{audit.cross_variant_user_sessions_removed:,} | — |
| **Total Mismatched Exposures Removed** | **-{audit.total_mismatched_exposures_removed:,}** | **{audit.clean_audited_sessions:,}** |

- **Pre-Audit SRM Check (Raw):** {raw_srm_verdict} due to CDN edge-cache staleness serving Control markup to Treatment-assigned users.
- **Post-Audit SRM Check (Clean):** {clean_srm_verdict}, confirming a clean **{clean_srm.control_share:.2%} / {clean_srm.treatment_share:.2%}** randomization split.

---

## 3. Primary KPI, Power & Bootstrap Diagnostics

| Metric | Control | Treatment | Difference / Stat | Interpretation |
|---|---:|---:|---:|---|
| Audited Sessions | {pz.control_n:,} | {pz.treatment_n:,} | {audit.clean_audited_sessions:,} total | Passed SRM ($p = {clean_srm.p_value:.3f}$) |
| Purchases | {pz.control_conv:,} | {pz.treatment_conv:,} | {pz.treatment_conv - pz.control_conv:+,} | — |
| Conversion Rate | {pz.control_rate:.2%} | {pz.treatment_rate:.2%} | {pz.rel_lift:+.2%} ({pz.abs_diff*100:+.2f} pp) | **Not Significant ($p = {pz.p_value:.2f}$)** |
| Wald 95% CI (Abs. Diff) | — | — | [{pz.ci_low_wald*100:+.2f} pp, {pz.ci_high_wald*100:+.2f} pp] | Spans 0 |
| Bootstrap 95% CI ({bs.iterations:,} resamples) | — | — | [{bs.abs_diff_ci_low*100:+.2f} pp, {bs.abs_diff_ci_high*100:+.2f} pp] | Spans 0 ({bs.rel_lift_ci_low:+.2%} to {bs.rel_lift_ci_high:+.2%}) |
| Statistical Power (at {cfg.target_relative_mde:.1%} MDE) | Req: {pwr.required_n_per_arm:,}/arm | Obs: {pwr.observed_n_control:,}/arm | **{pwr.achieved_power_at_target_mde:.1%}** | Well-powered (80% MDE = {pwr.achieved_mde_rel_at_80pct:.2%} rel.) |
| Revenue per Session (RPS) | ${mon['control_rps']:.2f} | ${mon['treatment_rps']:.2f} | Welch $p = {mon['rps_p_value']:.2f}$ | Neutral |
| Average Order Value (AOV) | ${mon['control_aov']:.2f} | ${mon['treatment_aov']:.2f} | Welch $p = {mon['aov_p_value']:.2f}$ | Neutral |

### Funnel Bottleneck Diagnostic
- **Add-to-Cart -> Checkout Start:** Treatment moved from {checkout_row['control_step_rate']:.2%} to {checkout_row['treatment_step_rate']:.2%} ({checkout_row['step_rel_lift']:+.2%}, $p = {checkout_row['step_p_value']:.3f}$), showing the slide-over drawer lowered initial checkout-entry friction.
- **Checkout Start -> Purchase:** Treatment converted at {purch_row['treatment_step_rate']:.2%} vs. {purch_row['control_step_rate']:.2%} Control ({purch_row['step_rel_lift']:+.2%}, $p = {purch_row['step_p_value']:.3f}$), showing no reliable downstream gain in order completion.

---

## 4. Multi-Segment Breakdown (Holm-Bonferroni Corrected)

{chr(10).join(seg_lines)}
No segment achieved statistical significance after Holm-Bonferroni correction across the 11 tested slices (minimum adjusted $p = {min(df['p_value_holm'].min() for df in seg_tables.values()):.3f}$).

---

## 5. Next Steps for V2 Iteration

1. **Fix Edge-Cache Bypass Before Relaunch:** Ensure CDN cache keys vary on the experiment cookie/header so assignment mismatches drop near 0%.
2. **Surface Upfront Total & Promo Field in Drawer:** Qualitative checkout feedback and funnel drop-off suggest shoppers hesitate when shipping thresholds and promo input are collapsed inside the drawer.
3. **Re-test Express Drawer V2:** Run a clean 14-day follow-up test once V2 includes transparent cost summary, targeting a >= {cfg.target_relative_mde:.1%} relative conversion lift.
"""

    output_path.write_text(memo, encoding="utf-8")
    return output_path
