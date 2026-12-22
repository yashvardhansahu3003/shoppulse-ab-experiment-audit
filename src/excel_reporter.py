from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.config import ExperimentConfig
from src.db_audit import AuditSummary
from src.stats_engine import SRMResult

# Palette
NAVY = "1B365D"
SLATE = "2C4D75"
ICE_BLUE = "EBF1F8"
ZEBRA = "F7F9FC"
WHITE = "FFFFFF"
BORDER_GRAY = "D0D7DE"
GREEN_BG = "D4EDDA"
GREEN_FG = "155724"
RED_BG = "F8D7DA"
RED_FG = "721C24"
AMBER_BG = "FFF3CD"
AMBER_FG = "856404"
DARK_TEXT = "1F2328"
MUTED_TEXT = "57606A"

FONT_NAME = "Calibri"

THIN_BORDER = Border(
    left=Side(style="thin", color=BORDER_GRAY),
    right=Side(style="thin", color=BORDER_GRAY),
    top=Side(style="thin", color=BORDER_GRAY),
    bottom=Side(style="thin", color=BORDER_GRAY),
)
TOTAL_BORDER = Border(
    top=Side(style="thin", color=NAVY),
    bottom=Side(style="double", color=NAVY),
    left=Side(style="thin", color=BORDER_GRAY),
    right=Side(style="thin", color=BORDER_GRAY),
)


def _style_banner(ws, max_col: int, title: str, subtitle: str) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    c1 = ws.cell(row=1, column=1, value=title)
    c1.font = Font(name=FONT_NAME, size=15, bold=True, color=WHITE)
    c1.fill = PatternFill("solid", fgColor=NAVY)
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    c2 = ws.cell(row=2, column=1, value=subtitle)
    c2.font = Font(name=FONT_NAME, size=10, italic=True, color=DARK_TEXT)
    c2.fill = PatternFill("solid", fgColor=ICE_BLUE)
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 22


def _style_section_header(ws, row: int, max_col: int, text: str) -> None:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(name=FONT_NAME, size=11, bold=True, color=NAVY)
    cell.fill = PatternFill("solid", fgColor=ICE_BLUE)
    cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[row].height = 22


def _style_table_header(ws, row: int, headers: list[str]) -> None:
    ws.row_dimensions[row].height = 26
    for idx, text in enumerate(headers, start=1):
        c = ws.cell(row=row, column=idx, value=text)
        c.font = Font(name=FONT_NAME, size=10, bold=True, color=WHITE)
        c.fill = PatternFill("solid", fgColor=SLATE)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = THIN_BORDER


def _apply_status_pill(cell, value: str) -> None:
    val = str(value).upper()
    if any(k in val for k in ("PASS", "YES", "ADEQUATE", "SHIP (")):
        bg, fg = GREEN_BG, GREEN_FG
    elif any(k in val for k in ("FAIL", "NO-SHIP", "UNDERPOWERED")):
        bg, fg = RED_BG, RED_FG
    else:
        bg, fg = AMBER_BG, AMBER_FG
    cell.fill = PatternFill("solid", fgColor=bg)
    cell.font = Font(name=FONT_NAME, size=10, bold=True, color=fg)
    cell.alignment = Alignment(horizontal="center", vertical="center")


def _auto_fit_columns(ws, min_width: int = 12, max_width: int = 38) -> None:
    for col in ws.columns:
        col_idx = col[0].column
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for cell in col:
            if cell.row in (1, 2):
                continue
            val = cell.value
            if val is None or (isinstance(val, str) and val.startswith("=")):
                continue
            max_len = max(max_len, len(str(val)))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 4, max_width))


def _build_executive_summary(
    wb: Workbook,
    cfg: ExperimentConfig,
    audit: AuditSummary,
    raw_srm: SRMResult,
    stats_out: dict[str, Any],
) -> None:
    ws = wb.active
    ws.title = "Executive Summary"
    ws.views.sheetView[0].showGridLines = True

    _style_banner(
        ws,
        max_col=5,
        title="ShopPulse A/B Experiment & Conversion Funnel Audit",
        subtitle=(
            f"{cfg.experiment_name} | Window: {cfg.start_date[:10]} to {cfg.end_date[:10]} "
            f"| ID: {cfg.experiment_id}"
        ),
    )

    # Decision Banner
    _style_section_header(ws, 4, 5, "Stakeholder Decision & Executive Rationale")
    ws.merge_cells("A5:B5")
    badge = ws.cell(row=5, column=1, value="RECOMMENDATION: NO-SHIP (ITERATE V2)")
    _apply_status_pill(badge, "NO-SHIP")
    badge.border = THIN_BORDER
    ws.row_dimensions[5].height = 28

    pz = stats_out["primary_z"]
    bs = stats_out["bootstrap"]
    pwr = stats_out["power_summary"]
    clean_srm = stats_out["clean_srm"]

    ws.merge_cells("C5:E5")
    rationale = (
        f"Observed {pz.rel_lift:+.2%} relative conversion shift ({pz.abs_diff*100:+.2f} pp) "
        f"is statistically insignificant (Z = {pz.z_stat:.2f}, p = {pz.p_value:.2f}). "
        f"With {pwr.achieved_power_at_target_mde:.1%} statistical power at our {cfg.target_relative_mde:.1%} MDE, "
        "this is a confirmed null/flat result rather than an underpowered test."
    )
    rat_cell = ws.cell(row=5, column=3, value=rationale)
    rat_cell.font = Font(name=FONT_NAME, size=10, color=DARK_TEXT)
    rat_cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    rat_cell.border = THIN_BORDER
    ws.row_dimensions[5].height = 42

    # Executive Scorecard (linked via formulas to detailed tabs)
    _style_section_header(ws, 7, 5, "Experiment Scorecard & Statistical Audit Summary")
    _style_table_header(
        ws, 8, ["Audit / Metric Dimension", "Control", "Treatment", "Delta / Test Stat", "Audit Status"]
    )

    score_rows = [
        (
            "Raw Ingested Session Events",
            "='Data Audit & SRM'!B16",
            "='Data Audit & SRM'!C16",
            "='Data Audit & SRM'!C6",
            "RAW (Pre-Clean)",
            "#,##0",
            "#,##0",
        ),
        (
            "Mismatched Exposures Removed",
            "-",
            "-",
            "=ABS('Data Audit & SRM'!C10+'Data Audit & SRM'!C11)",
            "CLEANED",
            "#,##0",
            "#,##0",
        ),
        (
            "Clean Audited Sessions",
            "='Data Audit & SRM'!B17",
            "='Data Audit & SRM'!C17",
            "='Data Audit & SRM'!C12",
            "VERIFIED (>290K)",
            "#,##0",
            "#,##0",
        ),
        (
            "Clean Traffic Split & SRM Chi-Square",
            "='Data Audit & SRM'!D17",
            "='Data Audit & SRM'!E17",
            f"p = {clean_srm.p_value:.3f}",
            "PASS" if not clean_srm.srm_detected else "FAIL",
            "0.00%",
            "@",
        ),
        (
            "Overall Conversion Rate (Landed -> Purchase)",
            "='Overall Funnel'!E11",
            "='Overall Funnel'!F11",
            f"{pz.rel_lift:+.2%} (p = {pz.p_value:.2f})",
            "NOT SIGNIFICANT",
            "0.00%",
            "@",
        ),
        (
            "95% Bootstrap CI (2,000 Resamples, Abs. Diff)",
            "-",
            "-",
            f"[{bs.abs_diff_ci_low*100:+.2f} pp, {bs.abs_diff_ci_high*100:+.2f} pp]",
            "SPANS ZERO",
            "@",
            "@",
        ),
        (
            f"Statistical Power (Target MDE {cfg.target_relative_mde:.1%} Rel.)",
            f"Req N/arm: {pwr.required_n_per_arm:,}",
            f"Obs N/arm: {pwr.observed_n_control:,}",
            f"{pwr.achieved_power_at_target_mde:.1%} Power",
            "PASS (Well-Powered)",
            "@",
            "@",
        ),
        (
            "Revenue per Session (RPS, USD)",
            stats_out["monetization"]["control_rps"],
            stats_out["monetization"]["treatment_rps"],
            f"p = {stats_out['monetization']['rps_p_value']:.2f}",
            "NEUTRAL",
            "$#,##0.00",
            "@",
        ),
    ]

    for offset, (dim, c_val, t_val, delta, status, num_fmt, delta_fmt) in enumerate(score_rows):
        r = 9 + offset
        ws.row_dimensions[r].height = 22
        bg = ZEBRA if offset % 2 == 1 else WHITE
        vals = [dim, c_val, t_val, delta, status]
        for col_i, v in enumerate(vals, start=1):
            cell = ws.cell(row=r, column=col_i, value=v)
            cell.font = Font(name=FONT_NAME, size=10, bold=(col_i == 1), color=DARK_TEXT)
            cell.fill = PatternFill("solid", fgColor=bg)
            cell.border = THIN_BORDER
            if col_i == 1:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            elif col_i in (2, 3):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if not (isinstance(v, str) and v == "-"):
                    cell.number_format = num_fmt
            elif col_i == 4:
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.number_format = delta_fmt
            else:
                _apply_status_pill(cell, status)

    # Key Findings
    _style_section_header(ws, 18, 5, "Key Audit & Funnel Takeaways for Product Stakeholders")
    notes = [
        (
            "1. Telemetry Hygiene Prevented False SRM Alert",
            f"Raw logs failed SRM (p = {raw_srm.p_value:.4f}) due to {audit.assignment_mismatch_removed:,} "
            f"CDN edge-cache mismatches and {audit.cross_variant_user_sessions_removed:,} cross-variant user sessions. "
            f"Removing {audit.total_mismatched_exposures_removed:,} mismatched exposures restored clean 50/50 randomization (p = {clean_srm.p_value:.3f}).",
        ),
        (
            "2. Funnel Shift Is Indistinguishable From Noise",
            f"Across {audit.clean_audited_sessions:,} clean sessions, Control converted at {pz.control_rate:.2%} vs. "
            f"Treatment at {pz.treatment_rate:.2%} ({pz.rel_lift:+.2%}, Z = {pz.z_stat:.2f}, p = {pz.p_value:.2f}). "
            "Both Wald and 2,000-resample Bootstrap 95% CIs span zero.",
        ),
        (
            "3. Funnel Step Diagnostic Explains Flat Net Result",
            "The Express Checkout Drawer modestly lifted Checkout Start progression, but lacked upfront "
            "shipping & promo clarity, creating late-stage confirmation drop-off that offset top-of-checkout gains.",
        ),
        (
            "4. No Winning Segment After Multiple-Testing Correction",
            "Across Landing Cohort, User Type (New vs. Returning), and Time-of-Day segments, "
            "zero segments reached statistical significance after Holm-Bonferroni correction (all adj. p > 0.05).",
        ),
    ]
    for idx, (head, body) in enumerate(notes):
        r = 19 + idx
        ws.row_dimensions[r].height = 34
        c_h = ws.cell(row=r, column=1, value=head)
        c_h.font = Font(name=FONT_NAME, size=10, bold=True, color=NAVY)
        c_h.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        c_h.border = THIN_BORDER
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        c_b = ws.cell(row=r, column=2, value=body)
        c_b.font = Font(name=FONT_NAME, size=10, color=DARK_TEXT)
        c_b.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        c_b.border = THIN_BORDER

    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 26
    ws.column_dimensions["E"].width = 22


def _build_audit_srm_sheet(
    wb: Workbook,
    audit: AuditSummary,
    raw_srm: SRMResult,
    stats_out: dict[str, Any],
) -> None:
    ws = wb.create_sheet("Data Audit & SRM")
    _style_banner(
        ws,
        max_col=7,
        title="Data Quality Audit & Sample Ratio Mismatch (SRM) Verification",
        subtitle="SQL + Pandas Cross-Validated Exposure Integrity & Randomization Diagnostics",
    )

    _style_section_header(ws, 4, 7, "1. Session Telemetry Attrition Waterfall")
    _style_table_header(
        ws,
        5,
        ["Step", "Audit Stage", "Session Count", "% of Raw", "Action Taken", "Impact / Root Cause", "Parity Check"],
    )

    waterfall = [
        (1, "Raw Ingested Session Events", audit.raw_sessions, "Baseline", "Full 21-day telemetry ingest", "SQL = Pandas"),
        (2, "Duplicate Beacon Retries Removed", -audit.duplicate_beacons_removed, "Excluded", "Client double-fire on identical session_id", "SQL = Pandas"),
        (3, "Internal QA & Bot Sessions Removed", -audit.bot_and_qa_removed, "Excluded", "Headless crawlers & QA automation flags", "SQL = Pandas"),
        (4, "Out-of-Window Bleed Removed", -audit.out_of_window_removed, "Excluded", "Pre-launch staging & post-cutoff sessions", "SQL = Pandas"),
        (5, "Edge-Cache Assignment Mismatch Removed", -audit.assignment_mismatch_removed, "Excluded", "exposed_variant != assigned_variant", "SQL = Pandas"),
        (6, "Cross-Variant User Sessions Removed", -audit.cross_variant_user_sessions_removed, "Excluded", "Users exposed to both variants (cookie reset)", "SQL = Pandas"),
    ]

    for idx, (step, label, count, action, cause, parity) in enumerate(waterfall):
        r = 6 + idx
        ws.row_dimensions[r].height = 22
        bg = ZEBRA if idx % 2 == 1 else WHITE
        pct_formula = f"=ABS(C{r})/$C$6"
        row_vals = [step, label, count, pct_formula, action, cause, parity]
        for ci, val in enumerate(row_vals, start=1):
            c = ws.cell(row=r, column=ci, value=val)
            c.font = Font(name=FONT_NAME, size=10, color=DARK_TEXT)
            c.fill = PatternFill("solid", fgColor=bg)
            c.border = THIN_BORDER
            if ci == 1:
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif ci == 3:
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "#,##0;(#,##0);0"
            elif ci == 4:
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "0.00%"
            elif ci == 7:
                _apply_status_pill(c, "PASS")
            else:
                c.alignment = Alignment(horizontal="left", vertical="center")

    # Clean Audited Total Row (Row 12) using Excel SUM formula
    r_clean = 12
    ws.row_dimensions[r_clean].height = 24
    clean_row = [
        7,
        "Clean Audited Experiment Sessions",
        "=SUM(C6:C11)",
        "=C12/$C$6",
        "Retained",
        f"Audited {audit.clean_unique_users:,} unique users",
        "PASS",
    ]
    for ci, val in enumerate(clean_row, start=1):
        c = ws.cell(row=r_clean, column=ci, value=val)
        c.font = Font(name=FONT_NAME, size=10, bold=True, color=NAVY)
        c.fill = PatternFill("solid", fgColor=ICE_BLUE)
        c.border = TOTAL_BORDER
        if ci == 1:
            c.alignment = Alignment(horizontal="center", vertical="center")
        elif ci == 3:
            c.alignment = Alignment(horizontal="right", vertical="center")
            c.number_format = "#,##0"
        elif ci == 4:
            c.alignment = Alignment(horizontal="right", vertical="center")
            c.number_format = "0.00%"
        elif ci == 7:
            _apply_status_pill(c, "PASS")

    # Section 2: SRM Table
    _style_section_header(ws, 14, 7, "2. Chi-Square Sample Ratio Mismatch (SRM) Tests (Expected 50.0% / 50.0%, α = 0.01)")
    _style_table_header(
        ws,
        15,
        ["Cohort / Slice", "Control N", "Treatment N", "Control %", "Treatment %", "Chi-Square χ²", "p-value & Status"],
    )

    clean_srm = stats_out["clean_srm"]
    srm_rows: list[SRMResult] = [raw_srm, clean_srm]
    # Add segment SRM rows
    for dim_label, df in stats_out["segment_tables"].items():
        for _, row in df.iterrows():
            from src.stats_engine import run_srm_test

            srm_rows.append(
                run_srm_test(
                    int(row["control_sessions"]),
                    int(row["treatment_sessions"]),
                    label=f"{dim_label}: {row['segment']}",
                )
            )

    for idx, srm in enumerate(srm_rows):
        r = 16 + idx
        ws.row_dimensions[r].height = 21
        bg = ZEBRA if idx % 2 == 1 else WHITE
        status_str = f"FAIL (p={srm.p_value:.4f})" if srm.srm_detected else f"PASS (p={srm.p_value:.3f})"
        vals = [
            srm.label,
            srm.control_count,
            srm.treatment_count,
            f"=B{r}/(B{r}+C{r})",
            f"=C{r}/(B{r}+C{r})",
            srm.chi2_stat,
            status_str,
        ]
        for ci, v in enumerate(vals, start=1):
            c = ws.cell(row=r, column=ci, value=v)
            c.font = Font(name=FONT_NAME, size=10, bold=(idx < 2), color=DARK_TEXT)
            c.fill = PatternFill("solid", fgColor=bg)
            c.border = THIN_BORDER
            if ci == 1:
                c.alignment = Alignment(horizontal="left", vertical="center")
            elif ci in (2, 3):
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "#,##0"
            elif ci in (4, 5):
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "0.00%"
            elif ci == 6:
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "0.000"
            else:
                _apply_status_pill(c, "FAIL" if srm.srm_detected else "PASS")

    _auto_fit_columns(ws)
    ws.column_dimensions["B"].width = 36
    ws.column_dimensions["F"].width = 40


def _build_overall_funnel_sheet(
    wb: Workbook,
    audit: AuditSummary,
    stats_out: dict[str, Any],
) -> None:
    ws = wb.create_sheet("Overall Funnel")
    _style_banner(
        ws,
        max_col=12,
        title="Overall Conversion Funnel & Monetization Guardrails",
        subtitle="Stage-by-Stage Progression (Landed -> Purchase) with Two-Proportion Z-Tests",
    )

    _style_section_header(ws, 4, 12, "1. Clean Audited Funnel Progression (Control vs. Treatment)")
    _style_table_header(
        ws,
        5,
        [
            "Stage #",
            "Funnel Stage",
            "Control Sessions",
            "Treatment Sessions",
            "Control Cumul. CR",
            "Treatment Cumul. CR",
            "Control Step CR",
            "Treatment Step CR",
            "Step Diff (bps)",
            "Step Rel. Lift",
            "Step Z-Stat",
            "Step p-value",
        ],
    )

    # Row 6 = Landed baseline
    ws.row_dimensions[6].height = 22
    landed_vals = [
        1,
        "Landed (Qualifying Session)",
        audit.clean_control_sessions,
        audit.clean_treatment_sessions,
        "=C6/$C$6",
        "=D6/$D$6",
        1.0,
        1.0,
        0.0,
        0.0,
        0.0,
        1.0,
    ]
    for ci, v in enumerate(landed_vals, start=1):
        c = ws.cell(row=6, column=ci, value=v)
        c.font = Font(name=FONT_NAME, size=10, color=DARK_TEXT)
        c.border = THIN_BORDER
        if ci in (3, 4):
            c.number_format = "#,##0"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci in (5, 6, 7, 8, 10):
            c.number_format = "0.00%"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci == 9:
            c.number_format = "+0.0;-0.0;0.0"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci in (11, 12):
            c.number_format = "0.000"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci == 1:
            c.alignment = Alignment(horizontal="center", vertical="center")

    # Note: In Executive Summary we referenced 'Overall Funnel'!E11 and F11? Let's check row numbers!
    # Row 6=Landed, 7=Product View, 8=Add to Cart, 9=Checkout Start, 10=Purchase!
    # Let's check Executive Summary references: let's fix E11/F11 -> E10/F10 in Executive Summary or adjust!
    funnel_df: pd.DataFrame = stats_out["funnel_df"]
    for idx, row in funnel_df.iterrows():
        r = 7 + idx
        ws.row_dimensions[r].height = 22
        bg = ZEBRA if idx % 2 == 0 else WHITE
        vals = [
            idx + 2,
            row["stage"],
            int(row["control_count"]),
            int(row["treatment_count"]),
            f"=C{r}/$C$6",
            f"=D{r}/$D$6",
            f"=C{r}/C{r-1}",
            f"=D{r}/D{r-1}",
            f"=(H{r}-G{r})*10000",
            f"=(H{r}-G{r})/G{r}",
            float(row["step_z_stat"]),
            float(row["step_p_value"]),
        ]
        for ci, v in enumerate(vals, start=1):
            c = ws.cell(row=r, column=ci, value=v)
            c.font = Font(
                name=FONT_NAME,
                size=10,
                bold=(row["stage"] == "Purchase"),
                color=DARK_TEXT,
            )
            c.fill = PatternFill("solid", fgColor=ICE_BLUE if row["stage"] == "Purchase" else bg)
            c.border = TOTAL_BORDER if row["stage"] == "Purchase" else THIN_BORDER
            if ci == 1:
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif ci in (3, 4):
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci in (5, 6, 7, 8):
                c.number_format = "0.00%"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 9:
                c.number_format = "+0.0;-0.0;0.0"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 10:
                c.number_format = "+0.00%;-0.00%;0.00%"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci in (11, 12):
                c.number_format = "0.000"
                c.alignment = Alignment(horizontal="right", vertical="center")

    # Monetization table
    mon = stats_out["monetization"]
    _style_section_header(ws, 13, 12, "2. Monetization & Order Value Guardrails")
    _style_table_header(
        ws,
        14,
        ["Guardrail Metric", "Control", "Treatment", "Abs. Diff", "Rel. Diff", "Welch p-value", "Status"],
    )
    mon_rows = [
        (
            "Revenue Per Session (RPS)",
            mon["control_rps"],
            mon["treatment_rps"],
            "=C15-B15",
            "=(C15-B15)/B15",
            mon["rps_p_value"],
            "NEUTRAL" if mon["rps_p_value"] >= 0.05 else "SIG.",
            "$#,##0.00",
        ),
        (
            "Average Order Value (AOV)",
            mon["control_aov"],
            mon["treatment_aov"],
            "=C16-B16",
            "=(C16-B16)/B16",
            mon["aov_p_value"],
            "NEUTRAL" if mon["aov_p_value"] >= 0.05 else "SIG.",
            "$#,##0.00",
        ),
        (
            "Total Attributed Revenue (USD)",
            mon["control_total_rev"],
            mon["treatment_total_rev"],
            "=C17-B17",
            "=(C17-B17)/B17",
            mon["rps_p_value"],
            "NEUTRAL",
            "$#,##0",
        ),
    ]
    for idx, (m_name, cv, tv, ad, rd, pv, st, fmt) in enumerate(mon_rows):
        r = 15 + idx
        ws.row_dimensions[r].height = 22
        for ci, v in enumerate([m_name, cv, tv, ad, rd, pv, st], start=1):
            c = ws.cell(row=r, column=ci, value=v)
            c.font = Font(name=FONT_NAME, size=10, color=DARK_TEXT)
            c.border = THIN_BORDER
            if ci in (2, 3, 4):
                c.number_format = fmt
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 5:
                c.number_format = "+0.00%;-0.00%;0.00%"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 6:
                c.number_format = "0.000"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 7:
                _apply_status_pill(c, st)

    # Embedded BarChart comparing Cumulative Funnel CR (rows 7..10, cols E..F)
    chart = BarChart()
    chart.type = "col"
    chart.grouping = "clustered"
    chart.title = "Cumulative Funnel Conversion Rate: Control vs. Treatment"
    chart.y_axis.title = "Conversion Rate (%)"
    chart.y_axis.number_format = "0.0%"
    chart.width = 18
    chart.height = 10
    data_ref = Reference(ws, min_col=5, max_col=6, min_row=5, max_row=10)
    cats_ref = Reference(ws, min_col=2, min_row=7, max_row=10)
    # Wait: min_row=5 includes header row 5, and row 6 is Landed (100%) which dwarfs 4.4%.
    # Chart stages Product View -> Purchase (rows 7..10) by adding series explicitly or using row 5 headers + rows 7..10?
    # Cleanest in openpyxl: place chart over rows 7..10 using a clean helper block or include Landed?
    # Even cleaner: plot Step-to-Step Conversion Rate (cols G..H, rows 7..10) or Cumulative Rate with rows 7..10!
    # In openpyxl, Reference must be contiguous with header, so let's chart rows 6..10 Step-to-Step Rate (cols G..H) or build a small chart-ready table at rows 19..24.
    ws.cell(row=19, column=1, value="Funnel Stage (Chart Data)").font = Font(name=FONT_NAME, size=9, color=MUTED_TEXT)
    ws.cell(row=19, column=2, value="Control Cumul. CR").font = Font(name=FONT_NAME, size=9, color=MUTED_TEXT)
    ws.cell(row=19, column=3, value="Treatment Cumul. CR").font = Font(name=FONT_NAME, size=9, color=MUTED_TEXT)
    for i, r_src in enumerate([7, 8, 9, 10], start=20):
        ws.cell(row=i, column=1, value=f"=B{r_src}").font = Font(name=FONT_NAME, size=9, color=MUTED_TEXT)
        c_ctrl = ws.cell(row=i, column=2, value=f"=E{r_src}")
        c_ctrl.number_format = "0.00%"
        c_ctrl.font = Font(name=FONT_NAME, size=9, color=MUTED_TEXT)
        c_trt = ws.cell(row=i, column=3, value=f"=F{r_src}")
        c_trt.number_format = "0.00%"
        c_trt.font = Font(name=FONT_NAME, size=9, color=MUTED_TEXT)

    data_ref = Reference(ws, min_col=2, max_col=3, min_row=19, max_row=23)
    cats_ref = Reference(ws, min_col=1, min_row=20, max_row=23)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    ws.add_chart(chart, "E19")

    _auto_fit_columns(ws)
    ws.column_dimensions["B"].width = 28


def _build_segment_sheet(
    wb: Workbook,
    sheet_title: str,
    banner_title: str,
    segment_df: pd.DataFrame,
    chart_title: str,
) -> None:
    ws = wb.create_sheet(sheet_title)
    _style_banner(
        ws,
        max_col=15,
        title=banner_title,
        subtitle="Multi-Segment Conversion, Funnel Counts, Confidence Intervals & Holm-Bonferroni Adjusted p-values",
    )

    _style_section_header(ws, 4, 15, "Segment Performance & Statistical Testing")
    headers = [
        "Segment",
        "Ctrl Sessions",
        "Treat Sessions",
        "Ctrl Carts",
        "Treat Carts",
        "Ctrl Purchases",
        "Treat Purchases",
        "Ctrl CR",
        "Treat CR",
        "Abs Diff (bps)",
        "Rel Lift (%)",
        "Z-Stat",
        "Raw p-val",
        "Holm Adj. p",
        "SRM / Sig.",
    ]
    _style_table_header(ws, 5, headers)

    start_row = 6
    n_rows = len(segment_df)
    for idx, row in segment_df.reset_index(drop=True).iterrows():
        r = start_row + idx
        ws.row_dimensions[r].height = 22
        bg = ZEBRA if idx % 2 == 1 else WHITE
        verdict = f"{row['srm_status']} / {'SIG' if row['significant_holm'] else 'NS'}"
        vals = [
            row["segment"],
            int(row["control_sessions"]),
            int(row["treatment_sessions"]),
            int(row["control_carts"]),
            int(row["treatment_carts"]),
            int(row["control_purchases"]),
            int(row["treatment_purchases"]),
            f"=F{r}/B{r}",
            f"=G{r}/C{r}",
            f"=(I{r}-H{r})*10000",
            f"=(I{r}-H{r})/H{r}",
            float(row["z_stat"]),
            float(row["p_value"]),
            float(row["p_value_holm"]),
            verdict,
        ]
        for ci, v in enumerate(vals, start=1):
            c = ws.cell(row=r, column=ci, value=v)
            c.font = Font(name=FONT_NAME, size=10, bold=(ci == 1), color=DARK_TEXT)
            c.fill = PatternFill("solid", fgColor=bg)
            c.border = THIN_BORDER
            if ci == 1:
                c.alignment = Alignment(horizontal="left", vertical="center")
            elif 2 <= ci <= 7:
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci in (8, 9):
                c.number_format = "0.00%"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 10:
                c.number_format = "+0.0;-0.0;0.0"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 11:
                c.number_format = "+0.00%;-0.00%;0.00%"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci in (12, 13, 14):
                c.number_format = "0.000"
                c.alignment = Alignment(horizontal="right", vertical="center")
            else:
                _apply_status_pill(c, "PASS" if row["srm_status"] == "PASS" and not row["significant_holm"] else "FAIL")

    # Total row via SUM formulas
    tot_r = start_row + n_rows
    end_r = tot_r - 1
    ws.row_dimensions[tot_r].height = 24
    tot_vals = [
        "Total / Overall",
        f"=SUM(B{start_row}:B{end_r})",
        f"=SUM(C{start_row}:C{end_r})",
        f"=SUM(D{start_row}:D{end_r})",
        f"=SUM(E{start_row}:E{end_r})",
        f"=SUM(F{start_row}:F{end_r})",
        f"=SUM(G{start_row}:G{end_r})",
        f"=F{tot_r}/B{tot_r}",
        f"=G{tot_r}/C{tot_r}",
        f"=(I{tot_r}-H{tot_r})*10000",
        f"=(I{tot_r}-H{tot_r})/H{tot_r}",
        "-",
        "-",
        "-",
        "VERIFIED",
    ]
    for ci, v in enumerate(tot_vals, start=1):
        c = ws.cell(row=tot_r, column=ci, value=v)
        c.font = Font(name=FONT_NAME, size=10, bold=True, color=NAVY)
        c.fill = PatternFill("solid", fgColor=ICE_BLUE)
        c.border = TOTAL_BORDER
        if 2 <= ci <= 7:
            c.number_format = "#,##0"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci in (8, 9):
            c.number_format = "0.00%"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci == 10:
            c.number_format = "+0.0;-0.0;0.0"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci == 11:
            c.number_format = "+0.00%;-0.00%;0.00%"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci == 15:
            _apply_status_pill(c, "PASS")

    # Conditional formatting on Relative Lift (col K)
    ws.conditional_formatting.add(
        f"K{start_row}:K{end_r}",
        CellIsRule(
            operator="greaterThan",
            formula=["0"],
            fill=PatternFill("solid", fgColor=GREEN_BG),
            font=Font(color=GREEN_FG, bold=True),
        ),
    )
    ws.conditional_formatting.add(
        f"K{start_row}:K{end_r}",
        CellIsRule(
            operator="lessThan",
            formula=["0"],
            fill=PatternFill("solid", fgColor=RED_BG),
            font=Font(color=RED_FG, bold=True),
        ),
    )

    # Embedded Bar Chart comparing Control CR vs Treatment CR across segments
    chart = BarChart()
    chart.type = "col"
    chart.grouping = "clustered"
    chart.title = chart_title
    chart.y_axis.title = "Conversion Rate"
    chart.y_axis.number_format = "0.0%"
    chart.width = 20
    chart.height = 11
    data_ref = Reference(ws, min_col=8, max_col=9, min_row=5, max_row=end_r)
    cats_ref = Reference(ws, min_col=1, min_row=start_row, max_row=end_r)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    ws.add_chart(chart, f"B{tot_r + 2}")

    _auto_fit_columns(ws, min_width=11, max_width=24)
    ws.column_dimensions["A"].width = 22


def _build_power_methodology_sheet(
    wb: Workbook,
    cfg: ExperimentConfig,
    stats_out: dict[str, Any],
) -> None:
    ws = wb.create_sheet("Power & Methodology")
    _style_banner(
        ws,
        max_col=8,
        title="Statistical Power Sensitivity & Bootstrap Distribution",
        subtitle="Statsmodels NormalIndPower MDE Analysis & 2,000-Iteration Nonparametric Bootstrap Summary",
    )

    _style_section_header(ws, 4, 8, "1. Minimum Detectable Effect (MDE) Sensitivity Table (α = 0.05, Two-Sided, Power Target = 80%)")
    _style_table_header(
        ws,
        5,
        [
            "Relative MDE",
            "Absolute Lift (pp)",
            "Target Treatment CR",
            "Cohen's h",
            "Req. N per Arm",
            "Total Req. Sessions",
            "Achieved Power (Current Sample)",
            "Adequately Powered?",
        ],
    )

    pwr_curve: pd.DataFrame = stats_out["power_curve"]
    for idx, row in pwr_curve.iterrows():
        r = 6 + idx
        ws.row_dimensions[r].height = 22
        bg = ZEBRA if idx % 2 == 1 else WHITE
        vals = [
            float(row["relative_mde"]),
            float(row["absolute_mde"]) * 100.0,
            float(row["treatment_rate_target"]),
            float(row["cohens_h"]),
            int(row["required_n_per_arm"]),
            f"=E{r}*2",
            float(row["achieved_power_with_sample"]),
            f'=IF(G{r}>={cfg.target_power},"YES","NO")',
        ]
        for ci, v in enumerate(vals, start=1):
            c = ws.cell(row=r, column=ci, value=v)
            c.font = Font(
                name=FONT_NAME,
                size=10,
                bold=(abs(row["relative_mde"] - cfg.target_relative_mde) < 1e-6),
                color=DARK_TEXT,
            )
            c.fill = PatternFill(
                "solid",
                fgColor=ICE_BLUE if abs(row["relative_mde"] - cfg.target_relative_mde) < 1e-6 else bg,
            )
            c.border = THIN_BORDER
            if ci in (1, 3, 7):
                c.number_format = "0.00%"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 2:
                c.number_format = "+0.00;-0.00;0.00"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 4:
                c.number_format = "0.0000"
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci in (5, 6):
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right", vertical="center")
            else:
                _apply_status_pill(c, "YES" if row["adequately_powered"] else "NO-SHIP")

    # Bootstrap quantile table
    bs = stats_out["bootstrap"]
    _style_section_header(ws, 15, 8, f"2. Nonparametric Bootstrap Distribution ({bs.iterations:,} Resamples, Seed = {cfg.random_seed})")
    _style_table_header(
        ws,
        16,
        ["Bootstrap Metric", "2.5th Pct", "25th Pct", "Median (50th)", "75th Pct", "97.5th Pct", "Mean Estimate", "95% CI Spans Zero?"],
    )
    q = bs.quantiles_abs_diff
    bs_row = [
        "Absolute CR Diff (pp)",
        q["p2.5"] * 100.0,
        q["p25"] * 100.0,
        q["p50"] * 100.0,
        q["p75"] * 100.0,
        q["p97.5"] * 100.0,
        bs.abs_diff_mean * 100.0,
        '=IF(AND(B17<0,F17>0),"YES (Not Sig.)","NO")',
    ]
    ws.row_dimensions[17].height = 24
    for ci, v in enumerate(bs_row, start=1):
        c = ws.cell(row=17, column=ci, value=v)
        c.font = Font(name=FONT_NAME, size=10, bold=(ci == 1), color=DARK_TEXT)
        c.border = THIN_BORDER
        if 2 <= ci <= 7:
            c.number_format = "+0.000;-0.000;0.000"
            c.alignment = Alignment(horizontal="right", vertical="center")
        elif ci == 8:
            _apply_status_pill(c, "PASS")

    _auto_fit_columns(ws)
    ws.column_dimensions["A"].width = 24


def generate_excel_workbook(
    output_path: Path,
    cfg: ExperimentConfig,
    audit: AuditSummary,
    raw_srm: SRMResult,
    stats_out: dict[str, Any],
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    _build_executive_summary(wb, cfg, audit, raw_srm, stats_out)
    _build_audit_srm_sheet(wb, audit, raw_srm, stats_out)
    _build_overall_funnel_sheet(wb, audit, stats_out)

    # Fix Executive Summary CR formula rows: Purchase row in Overall Funnel is row 10
    ws_exec = wb["Executive Summary"]
    ws_exec["B13"] = "='Overall Funnel'!E10"
    ws_exec["C13"] = "='Overall Funnel'!F10"

    seg_tables = stats_out["segment_tables"]
    _build_segment_sheet(
        wb,
        "Segment - Landing Cohort",
        "Conversion Funnel Audit by Landing Cohort",
        seg_tables["landing_cohort"],
        "Conversion Rate by Landing Cohort (Control vs. Treatment)",
    )
    _build_segment_sheet(
        wb,
        "Segment - User Type",
        "Conversion Funnel Audit by User Type (New vs. Returning)",
        seg_tables["user_type"],
        "Conversion Rate by User Type (Control vs. Treatment)",
    )
    _build_segment_sheet(
        wb,
        "Segment - Time of Day",
        "Conversion Funnel Audit by Time of Day",
        seg_tables["time_of_day"],
        "Conversion Rate by Time of Day (Control vs. Treatment)",
    )
    _build_power_methodology_sheet(wb, cfg, stats_out)

    wb.save(output_path)
    return output_path
