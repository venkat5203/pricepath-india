# Changelog

## v0.2.0 — Data readiness and market context

- CEDA parser now supports `t`, `p_modal`, `p_min`, `p_max` and `q` response fields, plus ISO and Unix timestamp date formats.
- CEDA commodity lookup prefers exact matches and rejects ambiguous partial matches.
- Mandi arrival quantities now have a separate database table, ingestion path and API endpoint.
- Arrival quantities preserve source units and are not normalized without explicit unit metadata.
- Added `/analytics/coverage`, `/analytics/matchability` and `/market-arrivals` endpoints.
- Added dashboard source coverage, freshness, arrival and matchability sections.
- DoCA parsing no longer substitutes approximate observation dates when report anchors are missing.
- Added mocked ingestion, schema-compatibility, coverage and API smoke tests.

## v0.1.0 — Initial automated prototype

- DoCA retail/wholesale snapshots and CEDA mandi price connectors.
- SQLite store, data validation, simulated stream, analytics, alert/action log, FastAPI and Streamlit.
