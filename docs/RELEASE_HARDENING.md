# Release hardening — 25 December 2026

- Distributed refresh slot: atomic database conditional upsert prevents independent API workers from starting concurrent manual/scheduled refreshes, with ten-minute start cooldown and a two-hour crash-recovery lease. Only the owning sync ID can release it. CLI administrative refresh should be run separately, not concurrently with live refresh. Lease expiry is a safety recovery, not a guarantee against overlap if a worker runs for over two hours.
- Source status and quality endpoints expose category-level diagnostics rather than raw upstream exception text (which may contain credential-bearing URLs). Private operational logs and database remain restricted; existing historical diagnostics were not deleted.
- Hosted database administrative mutations fail closed when API_WRITE_TOKEN is missing. The private research dashboard forwards configured tokens only to its admin endpoints. Procurement inputs stay in the Streamlit server session; use a private local instance for confidential quotes.
- Validated finite positive prices and arrivals; corrected-unit reimports now replace unit and record dimensions together. SQLite foreign key enforcement applies per connection. PostgreSQL forward migrations add simulation columns when absent.
- Operational alerts use recent DoCA observed prices, exact source/market level/geography/commodity/unit, valid quality and a comparison near 30 days. Old archived data and unverified units cannot trigger current price alerts. Simulated events remain separate.
- Price basket's current date is India Standard Time, independent of where the backend is hosted.
- Consumer website research page presents aggregate verified portfolio results at /research.html with methodology, gaps and source links. The separate native Power BI project still requires desktop refresh and rendering.
- Local suite: 125 Python tests passed; one PostgreSQL-only test skipped locally by design. Browser fixture check (including research page mobile layout) passed.
- CI adds actual PostgreSQL 16 service with integration tests and pg_dump/pg_restore into separate disposable database, comparing eight tables row-for-row. The integration fixture disables TLS only for loopback; application production TLS remains required. No production database is accessed or modified by this job.

Production PostgreSQL backup/restore and rollout require access to an authorized isolated destination and deployment coordination. Do not confuse the test fixture restore with a production restore.
