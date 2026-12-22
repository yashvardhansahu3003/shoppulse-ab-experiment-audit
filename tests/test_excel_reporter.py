from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from src.run_pipeline import run_all


def test_end_to_end_pipeline_outputs(tmp_path: Path) -> None:
    excel_out = tmp_path / "tracker.xlsx"
    memo_out = tmp_path / "memo.md"
    charts_out = tmp_path / "charts"
    docs_out = tmp_path / "docs"

    result = run_all(
        skip_regen=True,
        bootstrap_iters=500,
        output_excel=excel_out,
        output_memo=memo_out,
        output_charts=charts_out,
        output_docs=docs_out,
    )

    assert excel_out.exists()
    assert memo_out.exists()
    assert len(result["chart_paths"]) == 4
    for chart in result["chart_paths"]:
        assert chart.exists() and chart.stat().st_size > 1024

    index_html = docs_out / "index.html"
    cname_file = docs_out / "CNAME"
    assert index_html.exists() and "ShopPulse" in index_html.read_text(encoding="utf-8")
    assert cname_file.exists() and cname_file.read_text(encoding="utf-8").strip() == "shoppulse.dihh.in"

    wb = load_workbook(excel_out, data_only=False)
    expected_sheets = [
        "Executive Summary",
        "Data Audit & SRM",
        "Overall Funnel",
        "Segment - Landing Cohort",
        "Segment - User Type",
        "Segment - Time of Day",
        "Power & Methodology",
    ]
    assert wb.sheetnames == expected_sheets
    assert str(wb["Data Audit & SRM"]["C12"].value) == "=SUM(C6:C11)"
    assert str(wb["Executive Summary"]["B13"].value) == "='Overall Funnel'!E10"
    assert str(wb["Executive Summary"]["C13"].value) == "='Overall Funnel'!F10"
    assert len(wb["Overall Funnel"]._charts) == 1

    memo_text = memo_out.read_text(encoding="utf-8")
    assert "NO-SHIP" in memo_text
    assert "291,800" in memo_text
    assert "VERIFY" not in memo_text
