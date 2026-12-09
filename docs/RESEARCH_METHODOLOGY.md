# PRICEPATH India — Research Methodology

## Research question

When upstream commodity prices rise and later fall, do consumer retail prices adjust at the same speed and magnitude in both directions? If not, how large and persistent is the remaining consumer price burden, and what market evidence is available to explain it?

This is a testable research question. The application must not assume that asymmetric price adjustment exists in every product, market or time period.

## Unit of analysis

The preferred observation key is:

`commodity × variety/grade × market/geography × date × price level × normalized unit`

A retail and wholesale pair is eligible for a direct comparison only when product identity, geography, date and normalized unit match. A mandi price is an upstream market observation and must not automatically be joined to a national average retail price as if both described the same market.

## Primary datasets

### Department of Consumer Affairs (DoCA)

- National average retail price snapshots.
- National average wholesale price snapshots.
- Reported current and historical comparison anchors.
- Useful for a broad national retail/wholesale view.
- Limitation: the summary pages do not provide a complete daily observation for every commodity and centre. The initial parser stores only the dates actually present in the source report.

### CEDA Ashoka / AGMARKNET

- Commodity and market-level mandi observations.
- Useful for upstream agricultural market movements and market-to-market variation.
- Limitation: mandi modal prices are not equivalent to retail shelf prices; unit, grade, variety, location and reporting dates need matching.

### MoSPI CPI (planned connector)

- Item and group indices and inflation context.
- API access requires one-time registration and a short-lived access token, so this source is documented but not enabled in the first release.

## Main metrics

### 1. Absolute price change

`current price − comparison price`

Always show the rupee amount alongside the percentage change.

### 2. Percentage price change

`(current price / comparison price − 1) × 100`

### 3. Retail–wholesale observed gap

`matched retail price − matched wholesale price`

This is a gross observed price-level gap, not retailer profit or margin. It may include logistics, storage, spoilage, handling, quality, tax, timing and other costs.

### 4. Upward and downward short-run pass-through

The first release estimates:

`ΔRetail(t) = α + β_up × max(ΔWholesale(t), 0) + β_down × min(ΔWholesale(t), 0) + ε(t)`

The difference `β_up − β_down` is an exploratory short-run asymmetry measure. It is not sufficient by itself to establish long-run asymmetric adjustment or causation.

The first release requires at least 30 matched same-date observations. For research-grade conclusions, extend this into an asymmetric error-correction or NARDL approach with:

- unit-root and cointegration diagnostics,
- lag selection,
- seasonality controls,
- market and product fixed effects where appropriate,
- heteroskedasticity/autocorrelation-robust standard errors,
- stability and residual diagnostics,
- alternative sample windows and robustness checks.

### 5. Household basket impact

For user-entered quantities:

`basket cost = Σ(quantity_i × observed unit price_i)`

The app compares the latest available observation with the closest observation on or before the selected comparison date. The output is an example basket, not a population-representative CPI measure.

### 6. Price persistence

A future research release should estimate how many days a retail price remains above a pre-shock baseline after matched upstream prices have returned to their baseline band. Define a baseline window and tolerance before running the measurement; do not select thresholds after seeing results.

## Hypotheses to test

- H1: Retail prices respond to upstream cost increases with a different speed or magnitude than to upstream cost decreases.
- H2: The response differs across commodities and market structures.
- H3: Market-level arrivals, weather, transportation/fuel costs and seasonality explain part of observed price movements.
- H4: The extra household cost differs materially by basket composition and location.

The project may reject any of these hypotheses. A null or mixed result is still a valid analytical finding.

## Data quality and comparability checks

- Confirm commodity, variety/grade, geography, date and source.
- Normalize units without discarding the published unit.
- Detect non-positive prices, missing required fields, duplicated source identifiers and unexpected date formats.
- Preserve retrieval timestamp, source URL and original raw unit.
- Retain upstream revisions through source metadata or versioned ingestion in a later release.
- Flag stale observations and irregular reporting gaps.
- Never interpolate missing official observations without marking the value as estimated.

## Causal interpretation guardrails

A price increase after a weather event does not prove the weather event caused the increase. A retail price that remains high after one wholesale series declines does not prove excessive margins. Before making causal claims, test whether the series refer to the same product, grade, market, date and cost structure, and investigate inventory, contracts, freight, taxes, demand and other confounders.

## Evaluation plan

1. Unit tests: unit conversion, date parsing, validation, deduplication and synthetic scenario expectations.
2. Integration tests: source adapter → normalized observation → SQLite → analytics endpoint → alert/action log.
3. Historical backtest: choose an explicit sample window, withhold the latest periods, estimate pass-through on earlier observations and assess out-of-sample behavior.
4. Alert quality: label price-shock events and measure precision, recall and lead time against agreed thresholds.
5. Forecast quality: compare naive baseline, seasonal naive and ML models using walk-forward validation; report MAE/MAPE only when the target is appropriate and avoid MAPE for near-zero series.
6. Action effectiveness: compare observed post-action metrics with a documented baseline and note other events that could have affected the outcome.


## Release 0.2: market-arrival and matchability controls

### Separate measures

- Price observations live in `price_observations`.
- Arrival quantities live in `market_arrivals`.
- An arrival quantity is never represented as a price and is never inserted into the price table.
- When a physical unit is not explicitly returned by the upstream API, the value is retained as source-reported with an unverified-unit flag. No conversion or per-unit comparison is permitted.

### CEDA response compatibility

The CEDA/AGMARKNET adapter accepts the public response field aliases `t` (date), `p_modal` (modal price), `p_min`, `p_max`, and `q` (quantity), alongside descriptive aliases such as `date`, `modal_price`, and `arrival_qty`. It records the original response field names in metadata to support schema-drift diagnosis.

### Conservative commodity mapping

Commodity identifiers are resolved using exact case-insensitive names first. A partial match is accepted only when there is exactly one candidate. Ambiguous names are skipped and logged rather than selecting the first candidate.

### Matchability audit

Retail/wholesale pairs require exact matches on commodity, geography, observation date, normalized base unit and source. The matchability endpoint reports the matched sample count and only marks a series eligible for exploratory modelling at the configured minimum sample size. Eligibility does not establish causal validity.

### DoCA date integrity

The DoCA adapter uses only explicit dates exposed in the report. If the report date or expected historical anchors are missing, the adapter raises a parse error rather than assigning today's date or constructing approximate six-month/year dates.

### Source grain caveats

- DoCA daily summary: all-India average price snapshots with selected comparison dates, not a full daily historical panel.
- CEDA/AGMARKNET: agricultural mandi observations at the geography level returned by the endpoint.
- A state aggregate, district aggregate and mandi-market observation are separate analytical grains.
- A state-level mandi price cannot be paired with a national retail price to infer retail pass-through.
