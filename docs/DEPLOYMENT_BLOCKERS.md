# Deployment notes and remaining checks

- The current Windows database snapshot contains 1,620 rows, all `SIMULATOR` and explicitly synthetic. It contains no official public price observations and no market-arrival rows.
- The local source database is retained for development, but the production Postgres database starts empty. Production starts with synthetic seeding disabled.
- Public DoCA and CEDA ingestion must be verified using the live `/sources/runs` endpoint after deployment; upstream changes or outages may produce empty/failed runs.
- A public URL is not considered production-ready until Render health, PostgreSQL connectivity, Vercel API reads, and server-side sync proxy authentication are all verified.
- Exact retail–wholesale pass-through analytics remain unavailable until comparable same-source, same-geography, same-product, same-unit, same-date observations are actually present. No synthetic matches should be presented as empirical findings.
