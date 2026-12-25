# Release handoff — PRICEPATH India / Daily Basket

Recovery branch: recovery/research-completion. Existing production main and hosted database intentionally unchanged.

## Completed and independently checked
- Recovered historical research archive plus expanded four-commodity dataset: 24,999 observed rows, 11,079 exact daily matched pairs, 412 observed commodity-months. Original archive preserved. Separate local backups passed integrity checks.
- Reproducible exploratory NARDL/common-window comparison, five onset/end-point/lag sensitivity specifications for onion, fixed-date exploratory change test, and 39-month expanding-window benchmark. Three interpretable commodities; no statistically significant asymmetry after Holm adjustment. Potato refused because possible I(2). Historical unit caveat remains.
- NASA POWER reference-point and global World Bank crude benchmarks (108 monthly observations each), distinct geography/units. No unsubstantiated causal claims.
- Consumer basket, budget, local preferences, clipboard/print, offline notice, install icons, accessible keyboard navigation, source status, and web research showcase.
- Manual procurement quote comparator, explicit matching and delivered-cost criteria; no user quote data in public database.
- Server-side Gemini bridge verified with one real existing-production request; AI quota, shared sync lease, safe public errors, structured anonymous feedback with 500 daily aggregate cap and duplicate vote-ID prevention. Feedback contains no question/answer/location/IP in its table; counts are not representative. Retention is 90 days, pruned on a subsequent feedback submission.
- Power BI PBIP generator: six pages and eight imported snapshot tables. Validated 29 report/project JSON files using public Microsoft schemas and model.bim with Microsoft Analysis Services TOM 19.120.1. Native Power BI refresh, DAX execution and rendering must still be performed.
- Local 127 Python tests passed, one PostgreSQL integration skipped locally; 23 JavaScript unit tests passed in prior suite, real Chromium browser fixture including feedback passed.
- Cloud CI run 51787613577: all three jobs passed including PostgreSQL integration and pg_dump/pg_restore fixture drill. The test service never touched production or used production credentials. Current final commit runs this with feedback tables as well.

## User/owner external gates
1. Native Power BI Desktop: open local exports/pbip/PRICEPATH.pbip, refresh its embedded import model, visually verify six pages and Save As PBIX. The computer-use kernel failed repeatedly. The SDK validation is metadata only; do not represent this as a native PBIX.
2. Data: independently corroborate price-unit conventions for all historical commodity/state/year combinations. Obtain authorized NFDB fish export/API with unit, grade, date, market level and redistribution terms; obtain independently dated comparable non-Hyderabad shop/staple data and arrivals/fuel/freight where accessible. Never guess missing quotes. Existing national/market data remains separated from local prices.
3. Production: before releasing, owner coordinates verified managed backup and restore into an authorized isolated PostgreSQL destination, reviews migration, confirms API_WRITE_TOKEN and shared AI bridge are configured server-side, validates live frontend/backend version compatibility, then promotes reviewed releases with rollback plan. Preview uses existing production backend for unchanged features only; new backend-only features are not deployed there.
4. Legal/branding: owner reviews privacy and terms, source licenses/attribution including CEDA noncommercial restrictions, trademark/name and domain choice. No domain registration, payment or production infrastructure purchase undertaken.

## Key paths on this workstation
- data/research.db (original), data/research-expanded.db (expanded).
- exports/expanded/export_manifest.json, exports/expanded/research_comparison.json, exports/energy_context.json, exports/weather_context.json.
- exports/pbip/PRICEPATH.pbip (entire folder required).
- .backups/research-2026-12-25.db, .backups/research-expanded-2026-12-25.db.
- Source and reproducibility commands: docs/EXPANDED_RESEARCH_CHECKPOINT.md, docs/RELEASE_HARDENING.md, docs/OPERATIONS_AND_RELEASE.md.
- Public aggregate research showcase: /research.html on the branch preview.

The intended technical recovery work is complete pending final cloud checks and external gates. No evidence or functionality is claimed for unavailable sources or the unverified native PBIX.
