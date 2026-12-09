# PRICEPATH India — Vercel dashboard

This folder contains the static public dashboard. It reads from the FastAPI service; it does not contain database credentials or the backend write token.

## Required Vercel environment variables

- `PRICEPATH_API_BASE_URL`: public HTTPS URL of the FastAPI service, without a trailing slash.
- `PRICEPATH_WRITE_TOKEN`: same random value configured as `API_WRITE_TOKEN` on the backend. It is used only by the server-side `/api/sync` function and is never sent to browser JavaScript.

After changing variables, redeploy the Vercel project.

## Security

The browser makes read-only API calls. The Vercel serverless sync proxy adds the write token server-side. Never put the token in HTML, CSS, browser JavaScript or a public `NEXT_PUBLIC_*` variable.
