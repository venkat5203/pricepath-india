# PRICEPATH India — Deployment architecture (v0.4)

## Components

- **Vercel:** static public dashboard in `web/`, plus server-side `/api/config` and `/api/sync` functions.
- **Render:** containerized FastAPI backend, health-checked at `/health`.
- **Supabase Postgres:** persistent production data store in the Mumbai region. The local SQLite adapter remains available for development and tests.
- **GitHub:** canonical source repository and Actions CI workflow.

## Security boundaries

- Browser traffic is read-only. The browser never receives `API_WRITE_TOKEN` or the database URL.
- Vercel's serverless `/api/sync` handler attaches the write token server-side when it triggers a sync.
- Render protects `POST /sync`, `POST /demo/event`, and `PATCH /actions/{id}` when a token is configured.
- Supabase tables have RLS enabled. Public roles are granted SELECT only; writes are performed by the backend through its private Postgres connection.
- Local `.env`, database files, virtual environments and `.secrets/` must never be committed.

## Production data policy

Production has `SEED_DEMO_DATA=false`. No generated sample observations are presented as real market data. Synthetic data remains a local/test mode and carries `is_simulated=true`.

## Sources and refresh

The backend fetches Department of Consumer Affairs public retail/wholesale pages and CEDA/AGMARKNET Telangana data independently. Runs are persisted with status, errors and row counts. A failed upstream source must not be described as a successful ingestion.

## Deployment order

1. Push the repository and CI workflow to GitHub.
2. Create Render service using `render.yaml`; set `DATABASE_URL` and `CORS_ORIGINS` as secrets/manual variables.
3. Deploy the Render backend and confirm `/health` returns PostgreSQL.
4. Link Vercel to the GitHub repository with project root `web`.
5. Set Vercel `PRICEPATH_API_BASE_URL` and `PRICEPATH_WRITE_TOKEN` (server-side only).
6. Verify public dashboard reads and the authenticated source-sync proxy.

The first Render Blueprint sync requires a reviewed plan before it is applied.
