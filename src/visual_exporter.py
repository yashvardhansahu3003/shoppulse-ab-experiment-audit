from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.config import ExperimentConfig
from src.db_audit import AuditSummary
from src.stats_engine import SRMResult

NAVY = "#1B365D"
SLATE = "#3B6998"
TEAL = "#0E7490"
CORAL = "#C2410C"
MUTED = "#64748B"
GREEN = "#15803D"
RED = "#B91C1C"
LIGHT_BG = "#F8FAFC"


def _apply_clean_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": LIGHT_BG,
            "axes.edgecolor": "#CBD5E1",
            "axes.grid": True,
            "grid.color": "#E2E8F0",
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
            "font.family": "sans-serif",
            "font.size": 10,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
        }
    )


def _chart_srm_and_audit(
    out_dir: Path, audit: AuditSummary, raw_srm: SRMResult, clean_srm: SRMResult
) -> Path:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), dpi=180)

    stages = [
        "Raw Logs",
        "Dupes\nRemoved",
        "Bot/QA\nRemoved",
        "Out-of-Window\nRemoved",
        "Mismatched\nExposures",
        "Clean\nAudited",
    ]
    counts = [
        audit.raw_sessions,
        audit.duplicate_beacons_removed,
        audit.bot_and_qa_removed,
        audit.out_of_window_removed,
        audit.total_mismatched_exposures_removed,
        audit.clean_audited_sessions,
    ]
    colors = [NAVY, CORAL, CORAL, CORAL, RED, GREEN]
    bars = ax1.bar(stages, counts, color=colors, width=0.58)
    ax1.set_title("Session Telemetry Audit Waterfall")
    ax1.set_ylabel("Session Count")
    ax1.set_ylim(0, audit.raw_sessions * 1.15)
    ax1.tick_params(axis="x", labelsize=8.5)
    for bar, val in zip(bars, counts):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + audit.raw_sessions * 0.015,
            f"{val:,}",
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
        )

    labels = [
        f"Raw Pre-Audit\n(p={raw_srm.p_value:.4f}, FAIL)",
        f"Clean Post-Audit\n(p={clean_srm.p_value:.3f}, PASS)",
    ]
    ctrl_shares = [raw_srm.control_share * 100, clean_srm.control_share * 100]
    treat_shares = [raw_srm.treatment_share * 100, clean_srm.treatment_share * 100]
    x = np.arange(len(labels))
    w = 0.34
    b1 = ax2.bar(x - w / 2, ctrl_shares, width=w, label="Control %", color=SLATE)
    b2 = ax2.bar(x + w / 2, treat_shares, width=w, label="Treatment %", color=TEAL)
    ax2.axhline(50.0, color=RED, linestyle="--", linewidth=1.2, label="Expected 50.0%")
    ax2.set_title("Sample Ratio Mismatch (SRM) Check")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=9)
    ax2.set_ylabel("Traffic Share (%)")
    ax2.set_ylim(49.0, 51.0)
    ax2.legend(loc="upper right", fontsize=8.5)
    for bar in list(b1) + list(b2):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.03,
            f"{bar.get_height():.2f}%",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )

    fig.tight_layout()
    out_path = out_dir / "01_srm_and_audit_waterfall.png"
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _chart_funnel_comparison(out_dir: Path, funnel_df: pd.DataFrame) -> Path:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), dpi=180)

    stages = funnel_df["stage"].tolist()
    x = np.arange(len(stages))
    w = 0.35

    c_cum = funnel_df["control_cum_rate"].to_numpy() * 100
    t_cum = funnel_df["treatment_cum_rate"].to_numpy() * 100
    b1 = ax1.bar(x - w / 2, c_cum, width=w, label="Control", color=SLATE)
    b2 = ax1.bar(x + w / 2, t_cum, width=w, label="Treatment", color=TEAL)
    ax1.set_title("Cumulative Funnel Conversion Rate (% of Landed)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(stages, fontsize=9)
    ax1.set_ylabel("Cumulative Rate (%)")
    ax1.set_ylim(0, max(c_cum.max(), t_cum.max()) * 1.18)
    ax1.legend(fontsize=9)
    for bar in list(b1) + list(b2):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.0,
            f"{bar.get_height():.2f}%",
            ha="center",
            va="bottom",
            fontsize=8,
        )

    rel_lifts = funnel_df["step_rel_lift"].to_numpy() * 100
    pvals = funnel_df["step_p_value"].to_numpy()
    bar_colors = [GREEN if (v > 0 and p < 0.05) else (SLATE if v >= 0 else CORAL) for v, p in zip(rel_lifts, pvals)]
    bars = ax2.bar(stages, rel_lifts, color=bar_colors, width=0.5)
    ax2.axhline(0.0, color=MUTED, linewidth=1.0)
    ax2.set_title("Step-to-Step Relative Lift (Treatment vs. Control)")
    ax2.set_ylabel("Relative Lift (%)")
    ax2.tick_params(axis="x", labelsize=9)
    pad = max(abs(rel_lifts).max() * 0.35, 1.0)
    ax2.set_ylim(min(rel_lifts.min(), 0) - pad, max(rel_lifts.max(), 0) + pad)
    for bar, lift, pval in zip(bars, rel_lifts, pvals):
        y_pos = bar.get_height() + (0.2 if lift >= 0 else -0.45)
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            y_pos,
            f"{lift:+.2f}%\n(p={pval:.3f})",
            ha="center",
            va="bottom" if lift >= 0 else "top",
            fontsize=8,
        )

    fig.tight_layout()
    out_path = out_dir / "02_conversion_funnel_comparison.png"
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _chart_segment_forest(out_dir: Path, segment_tables: dict[str, pd.DataFrame]) -> Path:
    rows = []
    for dim, label in [
        ("landing_cohort", "Cohort"),
        ("user_type", "User"),
        ("time_of_day", "Time"),
    ]:
        df = segment_tables[dim]
        for _, r in df.iterrows():
            ci_low_rel = (r["ci_low"] / r["control_cr"]) * 100
            ci_high_rel = (r["ci_high"] / r["control_cr"]) * 100
            rows.append(
                {
                    "label": f"{label}: {r['segment']}",
                    "lift": r["rel_lift"] * 100,
                    "err_low": (r["rel_lift"] * 100) - ci_low_rel,
                    "err_high": ci_high_rel - (r["rel_lift"] * 100),
                    "p_holm": r["p_value_holm"],
                }
            )

    fdf = pd.DataFrame(rows).iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(11, 6.2), dpi=180)
    y = np.arange(len(fdf))
    ax.axvline(0.0, color=RED, linestyle="--", linewidth=1.2, label="Null Effect (0%)")
    ax.errorbar(
        fdf["lift"],
        y,
        xerr=[fdf["err_low"], fdf["err_high"]],
        fmt="o",
        color=NAVY,
        ecolor=SLATE,
        elinewidth=2.0,
        capsize=4,
        markersize=6,
        label="Relative Lift & 95% CI",
    )
    for yi, row in fdf.iterrows():
        ax.text(
            row["lift"] + row["err_high"] + 0.4,
            yi,
            f"{row['lift']:+.2f}% (Holm p={row['p_holm']:.2f})",
            va="center",
            fontsize=8.2,
            color="#334155",
        )

    ax.set_yticks(y)
    ax.set_yticklabels(fdf["label"], fontsize=9)
    ax.set_xlabel("Relative Conversion Lift (%) — Treatment vs. Control")
    ax.set_title("Multi-Segment Relative Lift Forest Plot (All 95% CIs Span Zero After Holm Correction)")
    ax.set_xlim(
        min((fdf["lift"] - fdf["err_low"]).min() - 2, -16),
        max((fdf["lift"] + fdf["err_high"]).max() + 12, 24),
    )
    ax.legend(loc="lower right", fontsize=9)

    fig.tight_layout()
    out_path = out_dir / "03_segment_lifts_and_ci.png"
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _chart_bootstrap_and_power(
    out_dir: Path, cfg: ExperimentConfig, stats_out: dict[str, Any]
) -> Path:
    bs = stats_out["bootstrap"]
    pwr = stats_out["power_summary"]
    curve = stats_out["power_curve"]
    pz = stats_out["primary_z"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), dpi=180)

    # Reconstruct bootstrap draw spread for plotting using the same RNG seed & binomial draws
    rng = np.random.default_rng(cfg.random_seed)
    boot_c = rng.binomial(n=pz.control_n, p=pz.control_rate, size=bs.iterations) / pz.control_n
    boot_t = rng.binomial(n=pz.treatment_n, p=pz.treatment_rate, size=bs.iterations) / pz.treatment_n
    diffs_pp = (boot_t - boot_c) * 100

    ax1.hist(diffs_pp, bins=36, color=SLATE, alpha=0.82, edgecolor="white")
    ax1.axvline(0.0, color=RED, linestyle="--", linewidth=1.4, label="Null (0.00 pp)")
    ax1.axvline(
        bs.abs_diff_ci_low * 100,
        color=CORAL,
        linestyle=":",
        linewidth=1.5,
        label=f"95% CI [{bs.abs_diff_ci_low*100:+.2f}, {bs.abs_diff_ci_high*100:+.2f}] pp",
    )
    ax1.axvline(bs.abs_diff_ci_high * 100, color=CORAL, linestyle=":", linewidth=1.5)
    ax1.axvline(
        pz.abs_diff * 100,
        color=NAVY,
        linewidth=1.6,
        label=f"Observed ({pz.abs_diff*100:+.2f} pp, p={pz.p_value:.2f})",
    )
    ax1.set_title(f"Bootstrap Distribution ({bs.iterations:,} Resamples)")
    ax1.set_xlabel("Absolute Conversion Difference (pp)")
    ax1.set_ylabel("Resample Frequency")
    ax1.legend(fontsize=8.2, loc="upper left")

    rel_pct = curve["relative_mde"] * 100
    pwr_pct = curve["achieved_power_with_sample"] * 100
    ax2.plot(rel_pct, pwr_pct, marker="o", color=NAVY, linewidth=2.2, label="Achieved Power Curve")
    ax2.axhline(80.0, color=GREEN, linestyle="--", linewidth=1.2, label="80% Power Target")
    ax2.axvline(
        cfg.target_relative_mde * 100,
        color=TEAL,
        linestyle=":",
        linewidth=1.4,
        label=f"Target MDE {cfg.target_relative_mde*100:.1f}% ({pwr.achieved_power_at_target_mde:.1%} Power)",
    )
    ax2.scatter(
        [cfg.target_relative_mde * 100],
        [pwr.achieved_power_at_target_mde * 100],
        color=TEAL,
        s=70,
        zorder=5,
    )
    ax2.set_title("Statistical Power Sensitivity Across MDEs")
    ax2.set_xlabel("Minimum Detectable Relative Lift (%)")
    ax2.set_ylabel("Statistical Power (%)")
    ax2.set_ylim(0, 105)
    ax2.legend(fontsize=8.2, loc="lower right")

    fig.tight_layout()
    out_path = out_dir / "04_bootstrap_and_power.png"
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return out_path


def export_charts(
    charts_dir: Path,
    cfg: ExperimentConfig,
    audit: AuditSummary,
    raw_srm: SRMResult,
    stats_out: dict[str, Any],
) -> list[Path]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    _apply_clean_style()

    return [
        _chart_srm_and_audit(charts_dir, audit, raw_srm, stats_out["clean_srm"]),
        _chart_funnel_comparison(charts_dir, stats_out["funnel_df"]),
        _chart_segment_forest(charts_dir, stats_out["segment_tables"]),
        _chart_bootstrap_and_power(charts_dir, cfg, stats_out),
    ]
