# Recovery completion checkpoint — 25 December 2026

## Reproducible research
- Telangana onion: historical source metadata implies wholesale rupees/quintal and retail rupees/kg; conversion is provisional until source-year conventions are independently verified.
- Continuous Jan 2015–Mar 2023 sample: 2,689 matched days, 99 months. Baseline long-run positive and negative coefficients 0.8383 and 0.8368, symmetry p=0.6832.
- Five sensitivity specifications (lag ceilings 1, 3, 4; first/last 12 months trimmed) give symmetry p-values 0.4797, 0.6832, 0.7705, 0.4306 and 0.5912. These are failures to reject symmetry, not proof of equality.
- Expanding-window 39-month lagged-model benchmark: MAE Rs 4.95/kg, RMSE Rs 7.98/kg, MAPE 16.66%; naive prior-month model MAE Rs 5.45/kg, RMSE Rs 8.57/kg, MAPE 17.81%. Historical benchmark only; actual publication lags/revisions not reconstructed.
- Fixed March 2020 interaction test p=0.7594 (exploratory change regression, not structural cointegration break or causal claim).
- NASA POWER Hyderabad reference-point temperature and precipitation context: 108 complete months 2015–2023, not statewide observations or causal estimates.
- Local artifacts: exports/research_robustness.json, exports/weather_context.csv, exports/research_selected_window.json, exports/monthly_matched_prices.csv. Generated data not committed.

## Product and verification
- Real source status and freshness; no fabricated substitutes for missing inputs.
- Basket coverage, compatible units, stale-value guard, saved-item retention, budget, clipboard and print.
- Shared database-backed AI quota; source/methodology/corrections page and optional weather appearance.
- Local: 98 Python tests, 23 JavaScript tests, desktop/mobile browser smoke using controlled fixtures.
- Existing public Vercel/Render production health/config and one Gemini request verified separately; these do not verify the new branch in production.

## Remaining release gates
- Verify source-year historical units independently; verify redistribution terms for raw data.
- Fish/local-market source coverage: no unsupported price or geographic equivalence.
- Actual Power BI deliverable, operational backup/restore drill, cloud CI/deployment verification.
- Owner approval of legal copy and any branding/domain purchase.
- Production main remains unchanged until release validation. No paid infrastructure activated.
