# ShopPulse A/B Experiment & Conversion Funnel Audit

**Live Interactive Dashboard:** [https://shoppulse.dihh.in](https://shoppulse.dihh.in)  
**Repository:** [shoppulse-ab-experiment-audit](https://github.com/yashvardhansahu3003/shoppulse-ab-experiment-audit)

End-to-end experimentation audit and conversion funnel analysis for **ShopPulse** (`exp_2026_11_express_checkout`, Nov 2–22, 2026), evaluating an **Express Slide-Over Checkout Drawer (Treatment)** against the **Standard Multi-Page Checkout (Control)** across **298,236** raw user sessions (**291,800** clean audited sessions).

---

## Key Findings & Decision

- **Recommendation:** **NO-SHIP (Hold V1 & Iterate)**
- **Telemetry Integrity:** Audited 298,236 raw sessions in SQL and Pandas, removing **3,840** mismatched control/treatment exposures (2,600 edge-cache assignment mismatches + 1,240 cross-variant contaminated sessions), plus 1,142 duplicate beacons, 1,038 bot/QA sessions, and 416 out-of-window events.
- **Randomization Verification (SRM):** Raw logs failed Chi-Square Sample Ratio Mismatch testing ($\chi^2 = 9.80$, $p = 0.0017$). Post-audit clean traffic (**291,800** sessions) passed SRM ($\chi^2 = 0.80$, $p = 0.370$, **49.92% / 50.08%** split).
- **Hypothesis Testing & Power:** Treatment converted at **4.40%** vs. **4.29%** Control (**+2.35%** relative lift / **+0.10 pp**), which was **statistically insignificant** (two-proportion $Z = 1.33$, $p = 0.18$; 2,000-resample bootstrap 95% CI `[-0.05 pp, +0.26 pp]`). Achieved **87.4% statistical power** at our 5.5% relative MDE target, confirming a true flat result rather than an underpowered test.
- **Multi-Segment Funnel Audit:** Delivered a 7-tab formula-driven Excel workbook ([ShopPulse_Experiment_Funnel_Tracker.xlsx](outputs/ShopPulse_Experiment_Funnel_Tracker.xlsx)), static dashboard ([https://shoppulse.dihh.in](https://shoppulse.dihh.in)), and stakeholder [Ship/No-Ship Decision Memo](reports/ship_no_ship_decision.md).

---

## Visual Audit Summary

### 1. Telemetry Audit & Sample Ratio Mismatch (SRM)
![Telemetry Audit & SRM](reports/charts/01_srm_and_audit_waterfall.png)

### 2. Stage-by-Stage Conversion Funnel
![Conversion Funnel Comparison](reports/charts/02_conversion_funnel_comparison.png)

### 3. Multi-Segment Lift & 95% Confidence Intervals
![Segment Lifts Forest Plot](reports/charts/03_segment_lifts_and_ci.png)

### 4. Bootstrap Distribution & Power Sensitivity
![Bootstrap & Power Analysis](reports/charts/04_bootstrap_and_power.png)

---

## Project Structure

```text
.
├── docs/
│   ├── CNAME                              # Custom domain config (shoppulse.dihh.in)
│   └── index.html                         # Interactive GitHub Pages dashboard
├── sql/
│   ├── 01_schema.sql                      # SQLite warehouse schema & indexes
│   ├── 02_audit_exposures.sql             # Deduplication, bot filter, mismatch & cross-variant removal
│   └── 03_funnel_aggregation.sql          # Overall & segmented funnel views
├── src/
│   ├── config.py                          # Experiment thresholds, seed, and repo-relative paths
│   ├── data_generator.py                  # Deterministic 298k-session telemetry generator
│   ├── db_audit.py                        # SQL execution + Pandas parity cross-validation
│   ├── stats_engine.py                    # SRM Chi-Square, Power, Z-test, Bootstrap, Holm-Bonferroni
│   ├── excel_reporter.py                  # Multi-sheet openpyxl workbook with formulas & charts
│   ├── decision_memo.py                   # Stakeholder Ship/No-Ship markdown report
│   ├── visual_exporter.py                 # Matplotlib PNG chart exporter
│   ├── web_exporter.py                    # Static HTML dashboard & CNAME exporter
│   └── run_pipeline.py                    # End-to-end CLI runner
├── outputs/
│   └── ShopPulse_Experiment_Funnel_Tracker.xlsx
├── reports/
│   ├── charts/                            # Exported PNG charts embedded above
│   └── ship_no_ship_decision.md
├── tests/
│   ├── test_audit.py
│   ├── test_stats_engine.py
│   └── test_excel_reporter.py
├── pyproject.toml
└── requirements.txt
```

---

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip setuptools
pip install -e .

# Generate data, run SQL/Pandas audit, stats tests, Excel workbook, PNG charts & docs/index.html
python -m src.run_pipeline

# Run test suite
pytest -v
```

### CLI Options
- `--skip-regen`: Reuse existing `data/shoppulse.db` instead of regenerating raw telemetry.
- `--bootstrap-iters N`: Override bootstrap resample count (default `2000`).
- `--output-excel PATH`: Custom path for the `.xlsx` tracker.
- `--output-memo PATH`: Custom path for the markdown decision memo.
- `--output-charts DIR`: Custom output directory for PNG charts.
- `--output-docs DIR`: Custom output directory for `index.html` and `CNAME`.
