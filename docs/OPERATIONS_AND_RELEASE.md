# Operational recovery and release gates

## Local research database backup
Run from the repository root using the project's virtual environment:
```powershell
python scripts/backup_sqlite.py data/research.db .backups/research-YYYY-MM-DD.db
```
The script takes a consistent SQLite snapshot, refuses overwrite, verifies SQLite integrity and reports SHA-256 and row counts. Keep archives private; do not upload raw data or credentials. Record the checksum separately. To restore for analysis, copy the verified snapshot to a NEW database filename and point DATABASE_PATH at the new file; never overwrite an active database. Validate counts, provenance, dates and a sample research run before switching application configuration.

25 Dec 2026 drill: 6,249 price observations, 2 source runs, 3 quality issues, zero arrivals/alerts/actions; all six tables compared row-for-row to the original. SHA-256 083945418fae1aca0bb5d7754969cba1ac7a23080124e1e1c6728b4616dbe61f. This is a local research drill, not a production PostgreSQL restore.

## Cloud
Before production rollout, take a managed PostgreSQL backup if supported by the active plan and test restoration to a separate instance, not the live database. If only logical backups are available, use authorized pg_dump/pg_restore against a clean destination. Document the backup date, tested restore, record counts and rollback owner. Do not copy environment variables into a repository or logs. The new database quota table is additive; existing production DB migration and multi-instance behavior need verification.

Use GitHub Actions, Vercel deployment and Render health/logs as primary signals. Check /health, /sources/status, freshness of actual source records, and API error/429 rates after deployment. If regressions occur, revert to the known-good deployment and investigate logs. Do not present unavailable or stale data as today's observed price.

## Source gaps
NFDB public [price dashboard](https://fmpisnfdb.in/prices/dashboard) exposes state/market/species/size/date selection and labels price in Rs, but does not establish a per-kg denominator from the displayed table and shows an all-rights-reserved notice. [NFDB's description](https://nfdb.gov.in/PDF/FMPIS_web.pdf) describes enumerator-collected retail and wholesale observations. Obtain an authorized export/API with explicit observation unit, market level, timestamp, species, size and redistribution terms before publishing live cards.

Local staple prices beyond Hyderabad, arrivals and fuel/freight remain limited by accessible, comparable, dated and authorized source data. Do not substitute national averages, hypothetical numbers or point weather data for city retail observations. The historical unit convention remains provisional. User feedback and PWA accessibility validation are separate product gates.

## Release verification
Recovery commit 82b827e: GitHub Actions run 51784458548 passed backend and frontend (including browser smoke); Vercel deployment dpl_BD6xYaNzsEpSCJmMunVXkfeWfhjR READY, preview only. Existing production health and one Gemini request were independently successful. Native .pbix still unverified; see powerbi/README.md. No trademark/domain purchase or production redeployment has occurred.
