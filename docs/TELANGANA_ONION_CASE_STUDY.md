# Telangana onion price transmission — exploratory observed-data case study

> Recovered PRICEPATH research workbench / RATEORA. Run date: 2026-12-25. This is a reproducible exploratory analysis, **not** a publication-validated causal finding.

## Question

Do Telangana state-level retail onion prices respond differently to wholesale increases and decreases?

## Data and validation

- India Data Portal historical DoCA [retail resource](https://ckandev.indiadataportal.com/dataset/price-monitoring/resource/45f8c494-03d2-46b5-aa1a-a5e3656c3da6) and [state wholesale resource](https://ckandev.indiadataportal.com/dataset/price-monitoring/resource/e6b8a69f-2701-4017-b24a-d16614c62000). Telangana state code 36, commodity Onion.
- Retail: 3,052 retained rows, 2015-01-02 to 2023-11-03. Wholesale: 3,197 retained of 3,203 scanned, 2015-01-03 to 2024-08-28; six malformed or missing-value rows excluded.
- Current datastore price field metadata declares Rs/Kg retail and Rs/Qtl. wholesale. Wholesale raw prices were divided by 100. The per-row unit is absent; historical commodity/year conventions remain provisional and require independent corroboration.
- 6,249 observations, 2,769 exact daily matches, 103 observed months. Full panel rejected because April–July 2023 are missing.
- Explicit pre-gap range 2015-01 through 2023-03 chosen on continuity grounds (not model significance). No interpolation or time compression.
- Selected range: 2,689 matched days; 99 continuous monthly means; 96 usable model observations after hold-back.

## Exploratory estimates

| Measure | Result |
|---|---:|
| Rising wholesale elasticity | 0.8383 |
| Falling wholesale elasticity | 0.8368 |
| Elasticity difference | 0.0015 |
| Difference 95% CI | -0.0057 to 0.0087 |
| Long-run symmetry Wald p-value | 0.6832 |
| Short-run symmetry Wald p-value | 0.2764 |
| Classical PSS bounds F statistic | 12.1441 |
| PSS upper-bound p-value | 0.00000053 |
| Error-correction coefficient | -0.6926 |
| Ljung-Box p-value | 0.6110 |
| ARCH LM p-value | 0.8053 |
| Descriptive recovery episodes | 15 |

The selected sample does not reject equal positive and negative long-run responses at 5%. It also does not reject short-run symmetry. This is **not proof of equal responses**, and it does not establish why retail prices moved. The bounds result supports a level relationship under the specified classical test assumptions. The recovery episodes are descriptive observations, not causal estimates.

Model: log-price UECM, positive and negative wholesale partial sums, seasonal indicators, AIC selection (p=1, q=1), common hold-back, case-3 classical PSS bounds test and HAC symmetry tests (5 lags).

## Reproduce locally

Open PowerShell from the repository root, using the project virtual environment:

    $env:DATABASE_URL=""
    $env:DATABASE_PATH="./data/research.db"
    $env:AUTO_SYNC_ON_START="false"
    $env:SEED_DEMO_DATA="false"
    python -m pricepath.cli backfill-idp --state Telangana --commodity Onion
    python -m pricepath.cli export-powerbi --output ./exports
    python -m pricepath.cli research-case --commodity Onion --geography Telangana --start-month 2015-01 --end-month 2023-03 --output exports/research_selected_window.json

Exports include exact matched daily and monthly tables, source runs, quality issues, and the model/recovery JSON. The local database and exports are intentionally gitignored. The source is independently retrievable; later source revisions may change counts.

## Remaining limitations and next verification

- Verify source-year and commodity-specific units, source revisions, daily sampling coverage, and missingness before publication.
- Estimate sensitivity to lag choice, endpoints, structural breaks and finite-sample critical values; investigate omitted supply, seasonality, cost and demand factors.
- No fish-price ingestion, household city expansion or production readiness claim is made by this case study.
