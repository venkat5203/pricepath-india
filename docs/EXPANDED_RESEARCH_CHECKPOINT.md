# Expanded research and product checkpoint — 25 December 2026

## Dataset and research
Recovered onion archive retained unchanged. Created separate data/research-expanded.db from verified backup. Imported Telangana Potato, Tomato and Rice from the same IDP historical retail/state-wholesale resources (no synthetic rows). Total 24,999 price observations, 11,079 daily matched pairs and 412 observed commodity-months across four commodities; 8 source runs, 13 quality issues. Verified SQLite snapshot .backups/research-expanded-2026-12-25.db (SHA-256 c3df9211e605558a7b46f67e9caf72afa437888396f7c73ad9fc779d8da7ae49). Exports remain local.

Predeclared common Jan 2015–Mar 2023 window, 99 months each, Holm family of four long-run symmetry tests:

| Commodity | Matched days | Rising elasticity | Falling elasticity | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|
| Onion | 2689 | 0.8383 | 0.8368 | 0.6832 | 1.0000 |
| Potato | 2691 | unavailable | unavailable | unavailable | unavailable |
| Tomato | 2687 | 0.8449 | 0.8380 | 0.2641 | 1.0000 |
| Rice | 2692 | 1.0339 | 0.9977 | 0.6046 | 1.0000 |

Potato failed the possible-I(2) diagnostic; no valid standard ARDL bounds model was issued. No interpretable test rejects symmetry after correction. This is not proof of equality or causal transmission; historical units remain provisional.

Independent historical unit corroboration: [NHB Horticultural Statistics at a Glance 2018](https://nhb.gov.in/statistics/Publication/Horticulture%20Statistics%20at%20a%20Glance-2018.pdf) Tables 8.7–8.18 cite DoCA Price Monitoring Cell for 2013–2018 onion/potato/tomato monthly national prices. Wholesale charts use Rs/Qtl, retail charts Rs/kg. The retail table headings inconsistently say Rs/Qtl, so do not treat this as per-row or all-year confirmation. [Current DoCA PMD](https://fcainfoweb.nic.in/) also explicitly labels retail Rs/kg and wholesale Rs/Qtl. Full state-level row/year verification remains open.

Context: NASA POWER Hyderabad reference point 108 months; World Bank Pink Sheet global average crude prices 108 months in nominal USD/barrel. Neither is a local fuel/freight price or proven cause. Source workbook hash saved in exports/energy_context.json. No actual arrivals data was obtained.

## Product
- Manual procurement workbench in Streamlit: comparable supplier quote specification, delivery area, unit, currency, dates, quantity, full fees; no automated purchase. Quote entries are session-only within the research app.
- Offline-safe PWA: keyboard skip link, labelled AI textarea, 192/512 icons, reduced-motion and offline browser checks, only offline notice cached. No market or AI response caching.
- Power BI project generator: six report pages and eight embedded snapshot model tables (four commodities, three context tables, model-results table). Generated local exports/pbip/PRICEPATH.pbip. All 29 schema-bearing report/project JSON files validated against Microsoft's public schemas. Native TMSL model load, rendering, and Save As PBIX not verified because the native automation kernel could not start.

## Reproduction
Use separate research database and the commands documented in the CLI help:
    python -m pricepath.cli backfill-idp --state Telangana --commodity Potato
    python -m pricepath.cli backfill-idp --state Telangana --commodity Tomato
    python -m pricepath.cli backfill-idp --state Telangana --commodity Rice
    python -m pricepath.cli export-powerbi --output exports/expanded
    python -m pricepath.cli research-compare --commodities Onion Potato Tomato Rice --geography Telangana --start-month 2015-01 --end-month 2023-03 --output exports/expanded/research_comparison.json
    python -m pricepath.cli energy-context --start-year 2015 --end-year 2023 --output exports/energy_context.json
    python powerbi/generate_pbip.py --exports exports --output exports/pbip-new
    python powerbi/validate_pbip.py exports/pbip-new

No paid services, purchases or production deployments initiated. Public source/market rights and owner approval remain external release gates.
