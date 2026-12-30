# PRICEPATH v0.3 — NARDL research methodology

## Research question

Do retail prices respond differently to upstream wholesale-price increases and decreases, after accounting for monthly seasonality and dynamic adjustment? When upstream prices retreat from a recent peak, what happens to observed retail prices in the following months?

The model is designed to test this hypothesis, not assume it is true.

## Eligible observations

The model begins with exact daily pairs. Retail and wholesale observations must have the same:

- canonical commodity name;
- exact geography/state reporting unit;
- observation date;
- source family;
- market level; and
- normalized unit.

Rows with `quality_status != valid` are excluded from observed-data models. A mandi modal price is not treated as retail or wholesale merely because its commodity label is the same. A state-level retail average is not paired with a national average.

Exact daily pairs are aggregated to calendar-month means. Missing months are not interpolated and not dropped to compress the time axis. If the monthly sequence has a gap, estimation is refused and the missing month list is returned.

The default minimum is 60 continuous monthly observations. This is a practical sample floor, not a universal theorem that 60 periods guarantees adequate statistical power.

## NARDL specification

Let `r_t` be log retail price and `w_t` be log wholesale price. Decompose wholesale-price changes into positive and negative partial sums:

\[
w_t^+ = \sum_{j=1}^{t}\max(\Delta w_j, 0), \qquad
w_t^- = \sum_{j=1}^{t}\min(\Delta w_j, 0)
\]

The unrestricted error-correction form is:

\[
\Delta r_t = c + \rho r_{t-1} + \theta^+ w_{t-1}^+ + \theta^- w_{t-1}^-
+ \sum_{i=1}^{p-1}\phi_i\Delta r_{t-i}
+ \sum_{j=0}^{q-1}\left(\pi_j^+\Delta w_{t-j}^+ + \pi_j^-\Delta w_{t-j}^-\right)
+ \text{seasonality}_t + \varepsilon_t
\]

The long-run response multipliers are:

\[
\beta^+ = -\theta^+/\rho, \qquad \beta^- = -\theta^-/\rho
\]

Long-run symmetry is tested with a Wald restriction `theta+ = theta-`. Short-run symmetry is tested by comparing the sum of positive and negative differenced terms. Both use HAC covariance estimates in the implementation.

## Estimation choices implemented

- Estimator: statsmodels `UECM` (unrestricted error-correction representation of an ARDL model).
- Positive/negative forcing-variable decomposition: cumulative positive and negative log-price changes.
- Frequency: monthly mean of exact matched daily observations.
- Deterministic terms: unrestricted intercept, no deterministic trend (ARDL bounds case 3).
- Seasonality: 11 monthly seasonal indicators for a 12-month period.
- Lag selection: AIC grid over `p=1..3`, `q=1..3` by default, with common hold-back to make candidate AIC comparisons use a consistent sample.
- Covariance: HAC with a data-size-based lag choice capped at 12.
- Integration diagnostics: ADF and KPSS on level series and first differences. Variables that appear I(2) are blocked because standard ARDL bounds inference is not valid for I(2) variables.
- Long-run level relationship: Pesaran-Shin-Smith ARDL bounds test, case 3. The response reports lower- and upper-bound p-values rather than treating the ambiguous interval as a binary result.
- Residual diagnostics: Ljung-Box for serial correlation and ARCH LM for conditional heteroskedasticity.

The asymmetry flag is set only when the bounds test supports a level relationship, the retail error-correction coefficient is negative, and the long-run symmetry Wald test rejects at 5%. A statistically significant coefficient by itself is not enough.

## Interpreting the bounds test

- `upper_pvalue < 0.05`: the test supports a level relationship even under the upper-bound case.
- `lower_pvalue > 0.10`: the test does not support a level relationship even under the lower-bound case.
- Otherwise: the result is inconclusive; do not interpret long-run multipliers as an established equilibrium.

Critical values and p-values depend on the deterministic specification, number of forcing variables, sample size and implementation. The app uses statsmodels' case-3 bounds-test implementation; for a published paper, reproduce the test in a dedicated research notebook and verify finite-sample sensitivity.

## Price recovery event study

The descriptive recovery endpoint identifies a month where wholesale price is at least a configured percentage below the maximum observed in the preceding lookback window (three months by default). It then compares retail and wholesale prices at that point and records one-, two- and three-month forward observations where available.

This provides a transparent event-level view of whether retail prices moved down after upstream prices retreated. It is not a causal event study: the mechanical lookback peak may not be the economically relevant cost peak, and other operating costs, inventories, demand, grade and local market conditions may change at the same time.

## Data source strategy

The current official DoCA daily summary contains current prices and a small set of historical anchor dates. It is useful for current context, but it is too sparse by itself for a 60-month monthly NARDL model.

To create a historical panel, v0.3 adds two India Data Portal resources based on DoCA price-monitoring records:

- Daily retail prices, state-level resource ID `45f8c494-03d2-46b5-aa1a-a5e3656c3da6`, portal metadata indicates 2015–2023.
- State-level daily wholesale prices, resource ID `e6b8a69f-2701-4017-b24a-d16614c62000`, portal metadata indicates 2015–2024.

The resource data dictionary exposes a numeric `Price` field but does not provide a unit column. PRICEPATH therefore uses a versioned, inspectable commodity-to-unit mapping maintained in `data/commodity_unit_map.json`, based on the current DoCA report's commodity/unit column. Mapped rows are explicitly labelled `provisional_current_doca_unit_map`, their metadata does not claim historical verification, and an aggregate quality issue is recorded in the source-run audit. Unmapped commodities are imported with `unit_unverified` status and excluded from matched analysis. This provisional conversion permits an exploratory panel but is not a publication-grade unit concordance. Before publishing an empirical result, verify the historical unit conventions against source-year documentation and revise the mapping; changes in units or commodity definitions can invalidate a long-run comparison.

The IDP backfill is historical research data, not a live feed. It is imported as a separate source family, while current daily DoCA and CEDA feeds continue through the normal synchronizer. The backfill is idempotent and batch-based.

## Known limitations

1. Even a significant NARDL asymmetry result is an observational association, not proof of collusion, excessive retail margins or a specific causal mechanism.
2. Retail and wholesale prices are not the complete cost stack. Freight, storage, spoilage, packaging, processing, rent, wages, taxes, inventory cost and contracts are not all measured.
3. State averages can conceal city, market, shop, grade and variety heterogeneity.
4. The historical IDP resources are finite-year extracts and their metadata/data updates differ. Actual overlap and missingness must be checked after ingestion.
5. ADF and KPSS tests have limited power and can disagree. Analysts must inspect plots, structural breaks and robustness tests.
6. A bounds test can be inconclusive. The app will not present long-run coefficients as established when this occurs.
7. Seasonal indicators do not fully control all market-specific seasonal, festival, weather or policy effects.
8. The first implementation does not yet include structural-break tests, market fixed effects, threshold asymmetry, bootstrap bounds critical values or out-of-sample forecasting.

## References

- Shin, Y., Yu, B. & Greenwood-Nimmo, M. (2014), “Modelling Asymmetric Cointegration and Dynamic Multipliers in a Nonlinear ARDL Framework.” https://doi.org/10.1007/978-1-4899-8008-3_9
- Statsmodels ARDL/UECM API: https://www.statsmodels.org/stable/tsa.html
- DoCA daily price report: https://fcainfoweb.nic.in/Reports/DB/DBprices.aspx
- India Data Portal retail resource: https://ckandev.indiadataportal.com/dataset/price-monitoring/resource/45f8c494-03d2-46b5-aa1a-a5e3656c3da6
- India Data Portal state wholesale resource: https://ckandev.indiadataportal.com/dataset/price-monitoring/resource/e6b8a69f-2701-4017-b24a-d16614c62000

**Recovery correction (2026-12-25):** Current IDP datastore field metadata reports retail Rs/Kg and state wholesale Rs/Qtl. Wholesale mass prices are divided by 100 before matching; unknown, non-kg, or missing/conflicting unit metadata is excluded. This supersedes any older unit-mapping guidance above. Commodity-specific historical units still require independent verification before publication.

The classical PSS bounds test uses nonrobust covariance with the tabulated asymptotic reference distribution; HAC covariance is retained for the symmetry Wald tests. An explicit sample range does not fill missing months, and the requested range remains visible in the result.
