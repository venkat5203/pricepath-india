# PRICEPATH India — Development Roadmap

## Release 0.1 — Working foundation

- SQLite event/observation store.
- DoCA retail and wholesale summary adapters.
- CEDA/AGMARKNET mandi adapter.
- Price normalization and validation.
- Explicit simulated event stream.
- Trend, spread, basket and exploratory asymmetry analytics.
- Rule-based alerts, proposed actions and outcome audit trail.
- FastAPI + Streamlit, source health and tests.

## Release 0.2 — Better matched market panel (implemented foundation)

- CEDA `t`/`p_modal` response aliases and conservative commodity ID resolution.
- Separate market-arrival table and API endpoint; source-reported units are preserved.
- Telangana market-level coverage and freshness audit.
- Exact retail/wholesale matchability report.
- Strict DoCA date-anchor validation; no inferred historical observation dates.

Remaining work in this milestone:
- Curated product/commodity/variety concordance table with reviewer-approved mappings.
- Telangana mandi reporting completeness and missing-day analysis.
- Market-level retail source acquisition where lawful and reliable.
- Duplicate/revision monitoring and row-level source lineage view.

## Release 0.3 — Research-grade econometrics

- Stationarity and cointegration tests.
- Asymmetric error-correction / NARDL models.
- Lag selection and confidence intervals.
- Seasonality, market effects and product effects.
- Rolling-origin backtests and model diagnostics.
- Commodity-level results with explicit sample sufficiency warnings.

## Release 0.4 — Context and AI investigations

- Weather and rainfall context for agricultural commodities.
- Fuel/freight proxies and input-cost series where available.
- Arrival quantity and supply availability features.
- Evidence graph linking a detected price movement to source observations.
- Local LLM explanation with structured evidence references.
- Human review and feedback on generated investigations.

## Release 0.5 — Portfolio and business usability

- Power BI executive report.
- Consumer household-basket workbench.
- Retailer/procurement cost workbench.
- Case studies with reproducible evidence and limitations.
- Deployment, CI pipeline, monitoring and demo environment.
