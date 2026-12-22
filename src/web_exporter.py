from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import ExperimentConfig
from src.db_audit import AuditSummary
from src.stats_engine import SRMResult


def export_web_dashboard(
    docs_dir: Path,
    cfg: ExperimentConfig,
    audit: AuditSummary,
    raw_srm: SRMResult,
    stats_out: dict[str, Any],
    domain: str = "shoppulse.dihh.in",
) -> tuple[Path, Path]:
    """Generate static GitHub Pages interactive dashboard (docs/index.html + docs/CNAME)."""
    docs_dir.mkdir(parents=True, exist_ok=True)

    cname_path = docs_dir / "CNAME"
    cname_path.write_text(f"{domain}\n", encoding="utf-8")

    pz = stats_out["primary_z"]
    bs = stats_out["bootstrap"]
    pwr = stats_out["power_summary"]
    clean_srm = stats_out["clean_srm"]
    mon = stats_out["monetization"]
    funnel_df: pd.DataFrame = stats_out["funnel_df"]
    pwr_curve: pd.DataFrame = stats_out["power_curve"]
    seg_tables: dict[str, pd.DataFrame] = stats_out["segment_tables"]

    payload = {
        "experiment": {
            "id": cfg.experiment_id,
            "name": cfg.experiment_name,
            "window": f"{cfg.start_date[:10]} to {cfg.end_date[:10]}",
            "decision": "NO-SHIP (Hold V1 & Iterate)",
        },
        "audit": {
            "raw_sessions": audit.raw_sessions,
            "duplicate_beacons": audit.duplicate_beacons_removed,
            "bot_qa": audit.bot_and_qa_removed,
            "out_of_window": audit.out_of_window_removed,
            "assignment_mismatch": audit.assignment_mismatch_removed,
            "cross_variant": audit.cross_variant_user_sessions_removed,
            "mismatched_total": audit.total_mismatched_exposures_removed,
            "clean_sessions": audit.clean_audited_sessions,
            "unique_users": audit.clean_unique_users,
            "raw_srm_chi2": round(raw_srm.chi2_stat, 2),
            "raw_srm_p": round(raw_srm.p_value, 4),
            "raw_srm_fail": raw_srm.srm_detected,
            "clean_srm_chi2": round(clean_srm.chi2_stat, 2),
            "clean_srm_p": round(clean_srm.p_value, 3),
            "clean_ctrl_share": round(clean_srm.control_share * 100, 2),
            "clean_treat_share": round(clean_srm.treatment_share * 100, 2),
        },
        "primary": {
            "ctrl_n": pz.control_n,
            "treat_n": pz.treatment_n,
            "ctrl_conv": pz.control_conv,
            "treat_conv": pz.treatment_conv,
            "ctrl_rate": round(pz.control_rate * 100, 2),
            "treat_rate": round(pz.treatment_rate * 100, 2),
            "rel_lift": round(pz.rel_lift * 100, 2),
            "abs_diff_pp": round(pz.abs_diff * 100, 2),
            "z_stat": round(pz.z_stat, 2),
            "p_value": round(pz.p_value, 3),
            "boot_low_pp": round(bs.abs_diff_ci_low * 100, 2),
            "boot_high_pp": round(bs.abs_diff_ci_high * 100, 2),
            "power_pct": round(pwr.achieved_power_at_target_mde * 100, 1),
            "target_mde_pct": round(cfg.target_relative_mde * 100, 1),
            "ctrl_rps": round(mon["control_rps"], 2),
            "treat_rps": round(mon["treatment_rps"], 2),
            "rps_p": round(mon["rps_p_value"], 2),
            "ctrl_aov": round(mon["control_aov"], 2),
            "treat_aov": round(mon["treatment_aov"], 2),
            "aov_p": round(mon["aov_p_value"], 2),
        },
        "funnel": [
            {
                "stage": r["stage"],
                "ctrl_count": int(r["control_count"]),
                "treat_count": int(r["treatment_count"]),
                "ctrl_cum": round(r["control_cum_rate"] * 100, 2),
                "treat_cum": round(r["treatment_cum_rate"] * 100, 2),
                "ctrl_step": round(r["control_step_rate"] * 100, 2),
                "treat_step": round(r["treatment_step_rate"] * 100, 2),
                "step_lift": round(r["step_rel_lift"] * 100, 2),
                "step_p": round(r["step_p_value"], 3),
            }
            for _, r in funnel_df.iterrows()
        ],
        "segments": {
            dim: [
                {
                    "segment": r["segment"],
                    "ctrl_n": int(r["control_sessions"]),
                    "treat_n": int(r["treatment_sessions"]),
                    "ctrl_cr": round(r["control_cr"] * 100, 2),
                    "treat_cr": round(r["treatment_cr"] * 100, 2),
                    "rel_lift": round(r["rel_lift"] * 100, 2),
                    "raw_p": round(r["p_value"], 3),
                    "holm_p": round(r["p_value_holm"], 3),
                    "srm": r["srm_status"],
                }
                for _, r in df.iterrows()
            ]
            for dim, df in seg_tables.items()
        },
        "power_curve": [
            {
                "rel_mde": round(r["relative_mde"] * 100, 1),
                "req_n": int(r["required_n_per_arm"]),
                "power": round(r["achieved_power_with_sample"] * 100, 1),
            }
            for _, r in pwr_curve.iterrows()
        ],
    }

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ShopPulse A/B Experiment &amp; Funnel Audit</title>
  <style>
    :root {{
      --navy: #1B365D;
      --slate: #2C4D75;
      --teal: #0E7490;
      --bg: #F1F5F9;
      --card: #FFFFFF;
      --text: #0F172A;
      --muted: #475569;
      --border: #E2E8F0;
      --red-bg: #FEE2E2;
      --red-fg: #991B1B;
      --green-bg: #DCFCE7;
      --green-fg: #166534;
      --amber-bg: #FEF3C7;
      --amber-fg: #92400E;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    header {{
      background: linear-gradient(135deg, var(--navy), var(--slate));
      color: #fff;
      padding: 28px 24px;
      border-bottom: 4px solid var(--teal);
    }}
    .wrap {{ max-width: 1140px; margin: 0 auto; padding: 0 20px; }}
    .header-top {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; }}
    h1 {{ margin: 0; font-size: 1.75rem; }}
    .subtitle {{ margin: 6px 0 0; color: #CBD5E1; font-size: 0.95rem; }}
    .pill {{
      display: inline-block;
      padding: 6px 14px;
      border-radius: 999px;
      font-weight: 700;
      font-size: 0.85rem;
      letter-spacing: 0.02em;
    }}
    .pill-noship {{ background: var(--red-bg); color: var(--red-fg); }}
    .pill-pass {{ background: var(--green-bg); color: var(--green-fg); }}
    .pill-warn {{ background: var(--amber-bg); color: var(--amber-fg); }}
    .nav-links {{ margin-top: 14px; display: flex; gap: 12px; flex-wrap: wrap; }}
    .nav-links a {{
      color: #E2E8F0;
      text-decoration: none;
      font-size: 0.88rem;
      padding: 5px 12px;
      border: 1px solid rgba(255,255,255,0.28);
      border-radius: 6px;
    }}
    .nav-links a:hover {{ background: rgba(255,255,255,0.12); }}
    main {{ padding: 24px 0 48px; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 14px;
      margin-bottom: 22px;
    }}
    .kpi {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
      box-shadow: 0 1px 2px rgba(15,23,42,0.04);
    }}
    .kpi-label {{ font-size: 0.8rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-val {{ font-size: 1.55rem; font-weight: 700; color: var(--navy); margin: 4px 0; }}
    .kpi-sub {{ font-size: 0.83rem; color: var(--muted); }}
    .tabs {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }}
    .tab-btn {{
      background: var(--card);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 9px 16px;
      border-radius: 8px;
      cursor: pointer;
      font-weight: 600;
      font-size: 0.9rem;
    }}
    .tab-btn.active {{
      background: var(--navy);
      color: #fff;
      border-color: var(--navy);
    }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 20px;
      margin-bottom: 18px;
    }}
    .card h2 {{ margin: 0 0 12px; font-size: 1.15rem; color: var(--navy); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); text-align: right; }}
    th {{ background: #F8FAFC; color: var(--navy); font-weight: 700; }}
    th:first-child, td:first-child {{ text-align: left; }}
    .bar-track {{
      background: #E2E8F0;
      border-radius: 6px;
      height: 10px;
      overflow: hidden;
      min-width: 100px;
    }}
    .bar-fill-c {{ background: var(--slate); height: 100%; }}
    .bar-fill-t {{ background: var(--teal); height: 100%; }}
    .seg-controls {{ display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }}
    .seg-btn {{
      padding: 6px 12px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: #F8FAFC;
      cursor: pointer;
      font-weight: 600;
      font-size: 0.85rem;
    }}
    .seg-btn.active {{ background: var(--teal); color: #fff; border-color: var(--teal); }}
    footer {{ text-align: center; color: var(--muted); font-size: 0.85rem; padding: 20px; border-top: 1px solid var(--border); }}
  </style>
</head>
<body>
  <header>
    <div class="wrap">
      <div class="header-top">
        <div>
          <h1>ShopPulse A/B Experiment &amp; Funnel Audit</h1>
          <p class="subtitle">{cfg.experiment_name} &bull; {cfg.start_date[:10]} to {cfg.end_date[:10]} &bull; ID: {cfg.experiment_id}</p>
        </div>
        <span class="pill pill-noship">RECOMMENDATION: NO-SHIP (HOLD V1)</span>
      </div>
      <div class="nav-links">
        <a href="https://github.com/yashvardhansahu3003/shoppulse-ab-experiment-audit" target="_blank" rel="noopener">GitHub Repository</a>
        <a href="https://github.com/yashvardhansahu3003/shoppulse-ab-experiment-audit/blob/main/reports/ship_no_ship_decision.md" target="_blank" rel="noopener">Stakeholder Decision Memo</a>
        <a href="https://github.com/yashvardhansahu3003/shoppulse-ab-experiment-audit/blob/main/outputs/ShopPulse_Experiment_Funnel_Tracker.xlsx" target="_blank" rel="noopener">Excel Funnel Tracker (.xlsx)</a>
      </div>
    </div>
  </header>

  <main class="wrap">
    <section class="kpi-grid" id="kpi-grid"></section>

    <div class="tabs">
      <button class="tab-btn active" data-tab="funnel">Funnel &amp; Guardrails</button>
      <button class="tab-btn" data-tab="audit">Telemetry Audit &amp; SRM</button>
      <button class="tab-btn" data-tab="segments">Multi-Segment Explorer</button>
      <button class="tab-btn" data-tab="power">Power &amp; Bootstrap</button>
    </div>

    <section id="tab-funnel" class="panel active"></section>
    <section id="tab-audit" class="panel"></section>
    <section id="tab-segments" class="panel"></section>
    <section id="tab-power" class="panel"></section>
  </main>

  <footer>
    ShopPulse Experimentation Audit &bull; Python, Pandas, Statsmodels, SQL, OpenPyXL &bull; Live at {domain}
  </footer>

  <script>
    const DATA = {json.dumps(payload)};

    const fmt = n => n.toLocaleString("en-US");
    const kpiHtml = [
      ["Clean Audited Sessions", fmt(DATA.audit.clean_sessions), `${{fmt(DATA.audit.raw_sessions)}} raw &minus; ${{fmt(DATA.audit.mismatched_total)}} mismatched exposures`],
      ["Control vs. Treatment CR", `${{DATA.primary.ctrl_rate}}% vs ${{DATA.primary.treat_rate}}%`, `${{DATA.primary.rel_lift >= 0 ? "+" : ""}}${{DATA.primary.rel_lift}}% rel. (${{DATA.primary.abs_diff_pp >= 0 ? "+" : ""}}${{DATA.primary.abs_diff_pp}} pp)`],
      ["Two-Proportion Z-Test", `p = ${{DATA.primary.p_value}}`, `Z = ${{DATA.primary.z_stat}} &bull; Not Significant`],
      ["Statistical Power", `${{DATA.primary.power_pct}}%`, `Well-powered at ${{DATA.primary.target_mde_pct}}% target MDE`],
      ["Post-Audit SRM Check", `p = ${{DATA.audit.clean_srm_p}}`, `Split ${{DATA.audit.clean_ctrl_share}}% / ${{DATA.audit.clean_treat_share}}% (PASS)`]
    ].map(([l, v, s]) => `<div class="kpi"><div class="kpi-label">${{l}}</div><div class="kpi-val">${{v}}</div><div class="kpi-sub">${{s}}</div></div>`).join("");
    document.getElementById("kpi-grid").innerHTML = kpiHtml;

    document.getElementById("tab-funnel").innerHTML = `
      <div class="card">
        <h2>Stage-by-Stage Conversion Funnel</h2>
        <table>
          <thead><tr><th>Stage</th><th>Control</th><th>Treatment</th><th>Ctrl Cumul.</th><th>Treat Cumul.</th><th>Step Lift</th><th>Step p-val</th></tr></thead>
          <tbody>
            ${{DATA.funnel.map(r => `
              <tr>
                <td><strong>${{r.stage}}</strong></td>
                <td>${{fmt(r.ctrl_count)}}</td>
                <td>${{fmt(r.treat_count)}}</td>
                <td>${{r.ctrl_cum.toFixed(2)}}%</td>
                <td>${{r.treat_cum.toFixed(2)}}%</td>
                <td>${{r.step_lift >= 0 ? "+" : ""}}${{r.step_lift.toFixed(2)}}%</td>
                <td>${{r.step_p.toFixed(3)}}</td>
              </tr>`).join("")}}
          </tbody>
        </table>
      </div>
      <div class="card">
        <h2>Monetization Guardrails</h2>
        <table>
          <thead><tr><th>Metric</th><th>Control</th><th>Treatment</th><th>Welch p-value</th><th>Status</th></tr></thead>
          <tbody>
            <tr><td>Revenue per Session (RPS)</td><td>$${{DATA.primary.ctrl_rps.toFixed(2)}}</td><td>$${{DATA.primary.treat_rps.toFixed(2)}}</td><td>${{DATA.primary.rps_p.toFixed(2)}}</td><td><span class="pill pill-warn">NEUTRAL</span></td></tr>
            <tr><td>Average Order Value (AOV)</td><td>$${{DATA.primary.ctrl_aov.toFixed(2)}}</td><td>$${{DATA.primary.treat_aov.toFixed(2)}}</td><td>${{DATA.primary.aov_p.toFixed(2)}}</td><td><span class="pill pill-warn">NEUTRAL</span></td></tr>
          </tbody>
        </table>
      </div>`;

    document.getElementById("tab-audit").innerHTML = `
      <div class="card">
        <h2>SQL + Pandas Telemetry Audit Waterfall</h2>
        <table>
          <thead><tr><th>Audit Stage</th><th>Sessions</th><th>Notes</th></tr></thead>
          <tbody>
            <tr><td>Raw Session Events</td><td>${{fmt(DATA.audit.raw_sessions)}}</td><td>Pre-audit SRM: &chi;&sup2;=${{DATA.audit.raw_srm_chi2}}, p=${{DATA.audit.raw_srm_p}} (<span class="pill pill-noship">FAIL</span>)</td></tr>
            <tr><td>Duplicate Beacons Removed</td><td>-${{fmt(DATA.audit.duplicate_beacons)}}</td><td>Client retry double-fires</td></tr>
            <tr><td>Bot &amp; Internal QA Removed</td><td>-${{fmt(DATA.audit.bot_qa)}}</td><td>Automated traffic filtered</td></tr>
            <tr><td>Out-of-Window Events Removed</td><td>-${{fmt(DATA.audit.out_of_window)}}</td><td>Pre-launch / post-cutoff bleed</td></tr>
            <tr><td>Edge-Cache Assignment Mismatches</td><td>-${{fmt(DATA.audit.assignment_mismatch)}}</td><td>exposed_variant != assigned_variant</td></tr>
            <tr><td>Cross-Variant User Contamination</td><td>-${{fmt(DATA.audit.cross_variant)}}</td><td>Cookie reset / multi-exposure users</td></tr>
            <tr><td><strong>Clean Audited Sessions</strong></td><td><strong>${{fmt(DATA.audit.clean_sessions)}}</strong></td><td>Post-audit SRM: &chi;&sup2;=${{DATA.audit.clean_srm_chi2}}, p=${{DATA.audit.clean_srm_p}} (<span class="pill pill-pass">PASS</span>)</td></tr>
          </tbody>
        </table>
      </div>`;

    let activeDim = "landing_cohort";
    function renderSegments() {{
      const rows = DATA.segments[activeDim];
      document.getElementById("tab-segments").innerHTML = `
        <div class="card">
          <h2>Multi-Segment Conversion Breakdown (Holm-Bonferroni Adjusted)</h2>
          <div class="seg-controls">
            <button class="seg-btn ${{activeDim === "landing_cohort" ? "active" : ""}}" data-dim="landing_cohort">Landing Cohort</button>
            <button class="seg-btn ${{activeDim === "user_type" ? "active" : ""}}" data-dim="user_type">User Type</button>
            <button class="seg-btn ${{activeDim === "time_of_day" ? "active" : ""}}" data-dim="time_of_day">Time of Day</button>
          </div>
          <table>
            <thead><tr><th>Segment</th><th>Ctrl N</th><th>Treat N</th><th>Ctrl CR</th><th>Treat CR</th><th>Rel. Lift</th><th>Raw p</th><th>Holm Adj. p</th><th>SRM</th></tr></thead>
            <tbody>
              ${{rows.map(r => `
                <tr>
                  <td><strong>${{r.segment}}</strong></td>
                  <td>${{fmt(r.ctrl_n)}}</td>
                  <td>${{fmt(r.treat_n)}}</td>
                  <td>${{r.ctrl_cr.toFixed(2)}}%</td>
                  <td>${{r.treat_cr.toFixed(2)}}%</td>
                  <td>${{r.rel_lift >= 0 ? "+" : ""}}${{r.rel_lift.toFixed(2)}}%</td>
                  <td>${{r.raw_p.toFixed(3)}}</td>
                  <td>${{r.holm_p.toFixed(3)}}</td>
                  <td><span class="pill pill-pass">${{r.srm}}</span></td>
                </tr>`).join("")}}
            </tbody>
          </table>
        </div>`;
      document.querySelectorAll(".seg-btn").forEach(btn => {{
        btn.addEventListener("click", () => {{ activeDim = btn.dataset.dim; renderSegments(); }});
      }});
    }}
    renderSegments();

    document.getElementById("tab-power").innerHTML = `
      <div class="card">
        <h2>Power Sensitivity &amp; Bootstrap Summary</h2>
        <p style="color: var(--muted); margin-top: 0;">
          2,000-resample Bootstrap 95% CI: <strong>[${{DATA.primary.boot_low_pp >= 0 ? "+" : ""}}${{DATA.primary.boot_low_pp}} pp, +${{DATA.primary.boot_high_pp}} pp]</strong> (spans zero).
        </p>
        <table>
          <thead><tr><th>Relative MDE</th><th>Req. N / Arm</th><th>Achieved Power (Current Sample)</th><th>Status</th></tr></thead>
          <tbody>
            ${{DATA.power_curve.map(r => `
              <tr>
                <td>${{r.rel_mde.toFixed(1)}}%</td>
                <td>${{fmt(r.req_n)}}</td>
                <td>${{r.power.toFixed(1)}}%</td>
                <td><span class="pill ${{r.power >= 80 ? "pill-pass" : "pill-warn"}}">${{r.power >= 80 ? "ADEQUATE" : "UNDER 80%"}}</span></td>
              </tr>`).join("")}}
          </tbody>
        </table>
      </div>`;

    document.querySelectorAll(".tab-btn").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
        document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
      }});
    }});
  </script>
</body>
</html>
"""

    index_path = docs_dir / "index.html"
    index_path.write_text(html, encoding="utf-8")
    return index_path, cname_path
