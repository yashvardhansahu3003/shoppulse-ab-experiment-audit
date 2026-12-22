from __future__ import annotations

import argparse
import logging
from pathlib import Path

from src.config import (
    CHARTS_DIR,
    DB_PATH,
    DEFAULT_CONFIG,
    DOCS_DIR,
    OUTPUT_DIR,
    PROJECT_ROOT,
    RAW_DATA_DIR,
    REPORTS_DIR,
    SQL_DIR,
    ExperimentConfig,
)
from src.data_generator import generate_and_load_database
from src.db_audit import execute_full_audit
from src.decision_memo import generate_decision_memo
from src.excel_reporter import generate_excel_workbook
from src.stats_engine import compute_funnel_and_segments, run_srm_test
from src.visual_exporter import export_charts
from src.web_exporter import export_web_dashboard


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return str(path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the ShopPulse A/B Experiment & Conversion Funnel Audit."
    )
    parser.add_argument(
        "--skip-regen",
        action="store_true",
        help="Reuse existing data/shoppulse.db instead of regenerating telemetry.",
    )
    parser.add_argument(
        "--bootstrap-iters",
        type=int,
        default=DEFAULT_CONFIG.bootstrap_iterations,
        help="Bootstrap resample iterations for CI estimation.",
    )
    parser.add_argument(
        "--output-excel",
        type=Path,
        default=OUTPUT_DIR / "ShopPulse_Experiment_Funnel_Tracker.xlsx",
    )
    parser.add_argument(
        "--output-memo",
        type=Path,
        default=REPORTS_DIR / "ship_no_ship_decision.md",
    )
    parser.add_argument("--output-charts", type=Path, default=CHARTS_DIR)
    parser.add_argument("--output-docs", type=Path, default=DOCS_DIR)
    return parser.parse_args()


def run_all(
    skip_regen: bool = False,
    bootstrap_iters: int = DEFAULT_CONFIG.bootstrap_iterations,
    output_excel: Path = OUTPUT_DIR / "ShopPulse_Experiment_Funnel_Tracker.xlsx",
    output_memo: Path = REPORTS_DIR / "ship_no_ship_decision.md",
    output_charts: Path = CHARTS_DIR,
    output_docs: Path = DOCS_DIR,
) -> dict[str, object]:
    cfg = ExperimentConfig(bootstrap_iterations=bootstrap_iters)

    if not skip_regen or not DB_PATH.exists():
        generate_and_load_database(
            db_path=DB_PATH, raw_dir=RAW_DATA_DIR, sql_dir=SQL_DIR, cfg=cfg
        )

    clean_df, audit = execute_full_audit(db_path=DB_PATH, sql_dir=SQL_DIR, cfg=cfg)
    raw_srm = run_srm_test(
        audit.raw_control_sessions,
        audit.raw_treatment_sessions,
        expected_control_share=cfg.expected_control_share,
        srm_alpha=cfg.srm_alpha,
        label="Raw Pre-Audit",
    )
    stats_out = compute_funnel_and_segments(clean_df, cfg=cfg)

    excel_path = generate_excel_workbook(
        output_path=output_excel,
        cfg=cfg,
        audit=audit,
        raw_srm=raw_srm,
        stats_out=stats_out,
    )
    memo_path = generate_decision_memo(
        output_path=output_memo,
        cfg=cfg,
        audit=audit,
        raw_srm=raw_srm,
        stats_out=stats_out,
    )
    chart_paths = export_charts(
        charts_dir=output_charts,
        cfg=cfg,
        audit=audit,
        raw_srm=raw_srm,
        stats_out=stats_out,
    )
    index_path, cname_path = export_web_dashboard(
        docs_dir=output_docs,
        cfg=cfg,
        audit=audit,
        raw_srm=raw_srm,
        stats_out=stats_out,
    )

    return {
        "audit": audit,
        "raw_srm": raw_srm,
        "stats": stats_out,
        "excel_path": excel_path,
        "memo_path": memo_path,
        "chart_paths": chart_paths,
        "index_path": index_path,
        "cname_path": cname_path,
    }


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    result = run_all(
        skip_regen=args.skip_regen,
        bootstrap_iters=args.bootstrap_iters,
        output_excel=args.output_excel,
        output_memo=args.output_memo,
        output_charts=args.output_charts,
        output_docs=args.output_docs,
    )
    audit = result["audit"]
    pz = result["stats"]["primary_z"]
    print(
        f"\n[ShopPulse Audit Complete]\n"
        f"  Raw Sessions:                 {audit.raw_sessions:,}\n"
        f"  Mismatched Exposures Removed: {audit.total_mismatched_exposures_removed:,}\n"
        f"  Clean Audited Sessions:       {audit.clean_audited_sessions:,}\n"
        f"  Clean SRM p-value:            {result['stats']['clean_srm'].p_value:.4f}\n"
        f"  Control vs Treatment CR:      {pz.control_rate:.2%} vs {pz.treatment_rate:.2%} "
        f"({pz.rel_lift:+.2%}, p={pz.p_value:.4f})\n"
        f"  Excel Tracker:                {_display_path(result['excel_path'])}\n"
        f"  Decision Memo:                {_display_path(result['memo_path'])}\n"
        f"  Charts Exported:              {len(result['chart_paths'])} PNGs in {_display_path(args.output_charts)}\n"
        f"  Web Dashboard:                {_display_path(result['index_path'])}\n"
    )


if __name__ == "__main__":
    main()
