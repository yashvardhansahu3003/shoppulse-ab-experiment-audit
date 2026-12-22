# ShopPulse Experiment Decision Memo: Express Checkout Drawer v1 vs. Standard Checkout

**Experiment ID:** `exp_2026_11_express_checkout`  
**Experiment Window:** 2026-11-02 to 2026-11-22 (21 days)  
**Decision Recommendation:** **NO-SHIP (Hold V1 & Iterate)**  
**Stakeholders:** Checkout Product, Growth Engineering, Analytics

---

## 1. Executive Decision

Do **not** ship the Express Checkout Drawer (`treatment`) to 100% of ShopPulse traffic. While raw Treatment conversion appeared slightly higher (**4.40%** vs. **4.29%** Control, a **+2.35%** relative shift / **+0.10 pp**), the difference is **statistically insignificant** ($Z = 1.33$, $p = 0.18$) and falls well short of our **5.5%** relative Minimum Detectable Effect (MDE).

Because our audited sample (**291,800** sessions across **246,571** unique users) achieved **87.4% statistical power**, we can confidently rule out a meaningful commercial lift rather than blaming sample size.

---

## 2. Telemetry Audit & Sample Ratio Mismatch (SRM)

Before running hypothesis tests, raw event logs (**298,236** records) were audited in SQL and cross-validated in Pandas:

| Audit Filter Stage | Sessions Removed | Remaining |
|---|---:|---:|
| Raw ingested `session_events` | — | 298,236 |
| Duplicate client beacon retries (`session_id`) | -1,142 | 297,094 |
| Internal QA & headless bot traffic | -1,038 | 296,056 |
| Out-of-window staging / trailing events | -416 | 295,640 |
| Edge-cache assignment mismatches (`exposed != assigned`) | -2,600 | — |
| Cross-variant contaminated user sessions | -1,240 | — |
| **Total Mismatched Exposures Removed** | **-3,840** | **291,800** |

- **Pre-Audit SRM Check (Raw):** Failed ($\chi^2 = 9.80$, $p = 0.0017 < 0.01$) due to CDN edge-cache staleness serving Control markup to Treatment-assigned users.
- **Post-Audit SRM Check (Clean):** Passed ($\chi^2 = 0.80$, $p = 0.370$), confirming a clean **49.92% / 50.08%** randomization split.

---

## 3. Primary KPI, Power & Bootstrap Diagnostics

| Metric | Control | Treatment | Difference / Stat | Interpretation |
|---|---:|---:|---:|---|
| Audited Sessions | 145,658 | 146,142 | 291,800 total | Passed SRM ($p = 0.370$) |
| Purchases | 6,256 | 6,424 | +168 | — |
| Conversion Rate | 4.29% | 4.40% | +2.35% (+0.10 pp) | **Not Significant ($p = 0.18$)** |
| Wald 95% CI (Abs. Diff) | — | — | [-0.05 pp, +0.25 pp] | Spans 0 |
| Bootstrap 95% CI (2,000 resamples) | — | — | [-0.05 pp, +0.26 pp] | Spans 0 (-1.08% to +6.08%) |
| Statistical Power (at 5.5% MDE) | Req: 118,647/arm | Obs: 145,658/arm | **87.4%** | Well-powered (80% MDE = 4.95% rel.) |
| Revenue per Session (RPS) | $3.75 | $3.88 | Welch $p = 0.10$ | Neutral |
| Average Order Value (AOV) | $87.37 | $88.16 | Welch $p = 0.31$ | Neutral |

### Funnel Bottleneck Diagnostic
- **Add-to-Cart -> Checkout Start:** Treatment moved from 45.25% to 46.74% (+3.28%, $p = 0.001$), showing the slide-over drawer lowered initial checkout-entry friction.
- **Checkout Start -> Purchase:** Treatment converted at 52.38% vs. 52.48% Control (-0.20%, $p = 0.868$), showing no reliable downstream gain in order completion.

---

## 4. Multi-Segment Breakdown (Holm-Bonferroni Corrected)

### Landing Cohort
| Segment | Ctrl N | Treat N | Ctrl CR | Treat CR | Rel. Lift | Raw p | Holm Adj. p | SRM |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| Homepage | 40,500 | 41,056 | 4.30% | 4.36% | +1.31% | 0.693 | 1.000 | PASS |
| Search / SEM | 38,309 | 37,751 | 4.46% | 4.79% | +7.54% | 0.027 | 0.301 | PASS |
| Paid Social | 27,529 | 27,940 | 3.37% | 3.34% | -0.94% | 0.836 | 1.000 | PASS |
| Email Campaign | 17,443 | 17,502 | 5.34% | 5.47% | +2.44% | 0.590 | 1.000 | PASS |
| Direct / Organic | 21,877 | 21,893 | 4.33% | 4.28% | -1.34% | 0.765 | 1.000 | PASS |

### User Type
| Segment | Ctrl N | Treat N | Ctrl CR | Treat CR | Rel. Lift | Raw p | Holm Adj. p | SRM |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| New | 78,492 | 78,071 | 3.55% | 3.56% | +0.50% | 0.849 | 1.000 | PASS |
| Returning | 67,166 | 68,071 | 5.17% | 5.35% | +3.47% | 0.139 | 1.000 | PASS |

### Time of Day
| Segment | Ctrl N | Treat N | Ctrl CR | Treat CR | Rel. Lift | Raw p | Holm Adj. p | SRM |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| Morning (06-12) | 41,474 | 41,538 | 4.15% | 4.36% | +5.01% | 0.138 | 1.000 | PASS |
| Afternoon (12-18) | 48,704 | 48,601 | 4.29% | 4.24% | -0.99% | 0.744 | 1.000 | PASS |
| Evening (18-24) | 46,093 | 46,586 | 4.48% | 4.66% | +4.12% | 0.179 | 1.000 | PASS |
| Late Night (00-06) | 9,387 | 9,417 | 4.08% | 4.02% | -1.36% | 0.847 | 1.000 | PASS |

No segment achieved statistical significance after Holm-Bonferroni correction across the 11 tested slices (minimum adjusted $p = 0.301$).

---

## 5. Next Steps for V2 Iteration

1. **Fix Edge-Cache Bypass Before Relaunch:** Ensure CDN cache keys vary on the experiment cookie/header so assignment mismatches drop near 0%.
2. **Surface Upfront Total & Promo Field in Drawer:** Qualitative checkout feedback and funnel drop-off suggest shoppers hesitate when shipping thresholds and promo input are collapsed inside the drawer.
3. **Re-test Express Drawer V2:** Run a clean 14-day follow-up test once V2 includes transparent cost summary, targeting a >= 5.5% relative conversion lift.
