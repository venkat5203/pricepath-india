# PRICEPATH India — Case Study Template

> Use only after a successful observed-data backfill. Replace every bracketed field with measured values. Never fill gaps with synthetic data and never present a hypothesis as a finding.

## 1. Executive question

[Example: Do onion retail prices in Telangana respond differently to wholesale price increases and decreases over the available historical period?]

## 2. Data provenance

| Field | Value |
|---|---|
| Retail resource | [resource ID / source URL] |
| Wholesale resource | [resource ID / source URL] |
| Retrieval timestamp | [UTC timestamp] |
| Source data date range | [first – last date] |
| Geography | [state / centre / market] |
| Commodity and grade | [canonical name + source label] |
| Published unit | [source unit] |
| Normalized unit | [base unit + conversion] |
| Raw rows scanned / retained / rejected | [counts] |
| Matched daily observations | [count] |
| Continuous monthly observations | [count] |

## 3. Data quality review

Document date parsing, duplicates, missing values, unit mapping, product-name concordance, source revisions, market coverage and any rows excluded. Attach the PRICEPATH source-run and matchability exports.

## 4. Descriptive evidence

- Price change in rupees per normalized unit: [value]
- Price change in percent: [value]
- Retail series summary: [value]
- Wholesale series summary: [value]
- Number and duration of wholesale retreat episodes: [value]
- Household basket quantity and incremental cost: [value]

Include time-series plots with observation frequency and source clearly labelled.

## 5. Econometric specification

- Model: [NARDL / UECM specification]
- Monthly aggregation: [method]
- Sample window: [start – end]
- Observations: [n]
- Selected lags: [p, q]
- Deterministic terms / seasonality: [details]
- HAC covariance specification: [details]
- Integration diagnostics: [ADF/KPSS results]
- Bounds test: [statistic and lower/upper p-values]
- Long-run symmetry Wald test: [statistic, p-value]
- Short-run symmetry Wald test: [statistic, p-value]
- Residual diagnostics: [Ljung-Box, ARCH and other tests]

## 6. Findings

State only what the evidence supports. Distinguish statistical association from causal explanation. Include confidence intervals, uncertainty and null/inconclusive results.

## 7. Alternative explanations and limitations

Discuss inventory costs, freight, storage, spoilage, processing, packaging, energy, labour, taxes, contracts, product quality, seasonal conditions, demand and local market composition. Identify which factors were measured and which remain unobserved.

## 8. Business / consumer implication

[Describe a cautious, evidence-based investigation or cost-management action. Do not claim an intervention worked unless you measured an observed post-action outcome against a documented baseline.]

## 9. Reproducibility

- Project release / commit: [version / SHA]
- Commands executed: [commands]
- Export manifest: [path]
- Test results: [result]
- Known limitations: [list]
