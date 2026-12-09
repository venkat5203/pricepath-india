# PRICEPATH India — Competitive Positioning

## Product thesis

PRICEPATH is not intended to replace TradingView, Trading Economics, Price2Spy, DataWeave or India's official price-monitoring systems. Those products and systems solve adjacent problems well. PRICEPATH is a focused analytical workbench for investigating price transmission and consumer affordability using public price observations.

## Adjacent products and systems

| Product / system | Primary job it is known for | What PRICEPATH learns from it | PRICEPATH's narrower research focus |
|---|---|---|---|
| TradingView | Financial-market charting, technical analysis, alerts and market data | Fast charts, flexible time ranges, indicators and user-facing alerts | Compare market/commodity prices with retail-price and affordability observations where data can be matched |
| Trading Economics | Economic indicators, financial-market series, calendars and forecasts | Broad economic context and consistent time-series presentation | Trace item/commodity price changes through available upstream and consumer-price levels |
| Price2Spy | Competitor online-price and product monitoring for retailers/manufacturers | Product matching, change detection and commercial alerts | Investigate upstream-cost movements, price-adjustment asymmetry and consumer basket burden |
| DataWeave | Retail/e-commerce competitive intelligence, product matching and assortment analytics | Product identity resolution across different product listings | Research price transmission and persistence rather than competitor repricing alone |
| Department of Consumer Affairs price monitoring | Official monitoring of essential-commodity retail and wholesale prices | Use official published observations as an evidence source | Add reproducible analytics, cross-source quality checks, pass-through diagnostics and household-basket calculations |
| AGMARKNET / CEDA | Agricultural market / mandi price observations | Market-level upstream context | Keep mandi, wholesale and retail levels distinct; compare only with defensible product/location/unit matches |

This table summarizes product positioning at a high level; it is not a complete feature-by-feature audit of each vendor. Existing platforms may support custom integrations, scripts or reports that overlap with individual PRICEPATH features.

## The differentiator is a workflow, not a chart

A historical chart answers: **What did this price do?**

PRICEPATH aims to investigate:

1. **Detect:** Which item or market has experienced a price shock?
2. **Trace:** What happened to the related mandi, wholesale and retail observations?
3. **Align:** Are product identity, grade/variety, geography, date and unit sufficiently comparable?
4. **Test:** Do retail prices respond differently to upstream increases and decreases?
5. **Quantify:** What is the absolute rupee impact on a specified household basket?
6. **Explain:** Which potential drivers are supported by available observations, and which remain hypotheses?
7. **Act and verify:** What low-risk investigation or sourcing action was proposed, and what changed afterward?

The first release implements parts of this workflow. It does not yet have a comprehensive matched supply-chain panel, causal identification strategy, or automatic real-world intervention capability.

## Why existing public data is not enough by itself

- DoCA summary reports and CEDA/AGMARKNET observations have different geography, coverage, product descriptions, units and temporal structure.
- An all-India retail average cannot automatically be paired with a Telangana mandi quote.
- A mandi modal price is not the same as a consumer shelf price.
- A retail-minus-wholesale spread is not retailer profit. It can include freight, storage, spoilage, handling, tax, quality, timing and other costs.
- Falling raw commodity prices do not prove that a finished-product price should immediately fall. Inventory, contracts, processing, energy, labour, packaging, demand and replacement costs also matter.

For these reasons, PRICEPATH uses strict matching, preserves source metadata and returns an insufficient-data status rather than forcing an invalid comparison.

## What could become defensible novelty in later releases

1. **Matched market panel:** Build a verified commodity / variety / grade concordance and reporting-centre map.
2. **Price-recovery clock:** Define a pre-shock baseline and estimate the time taken for upstream and downstream prices to return to a specified band.
3. **Research-grade asymmetric model:** Add unit-root and cointegration tests, asymmetric error-correction / NARDL specifications, lag selection, robust errors and stability diagnostics.
4. **Context evidence graph:** Link each alert to source observations for market arrivals, weather, fuel/freight proxies, seasonality and other available covariates.
5. **Household basket workbench:** Let users compare explicit quantities and location-specific observed prices while keeping the basket distinct from official CPI.
6. **Intervention evaluation:** Record a baseline, a proposed action, the action date and observed follow-up metric; use a comparison group or interrupted time-series design where feasible.

These features could improve differentiation, but their value depends on data coverage and validation. They should not be described as unique in the entire market without a broader competitor study.

## Portfolio positioning

A truthful résumé / interview description for v0.1:

> Built a Python-based price-intelligence application that ingests public Indian retail, wholesale and mandi price data, normalizes and validates observations, stores source lineage in SQLite, and exposes price trends, household-basket cost comparisons and exploratory asymmetric pass-through diagnostics through FastAPI and Streamlit. Added a labelled event simulator, rule-based investigation alerts, action-outcome audit trail and deterministic/optional local-LLM explanations.

Do not claim that v0.1 proves price gouging, identifies a retailer's margin, predicts every future price, or automatically changes market prices. Those claims are outside the implemented scope.
