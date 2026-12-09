# PRICEPATH India - Vercel consumer dashboard

This folder contains the public shopper dashboard. It reads price evidence from the FastAPI service; it does not contain database credentials, model credentials, or backend write tokens.

## Required Vercel environment variables

- `PRICEPATH_API_BASE_URL`: public HTTPS URL of the FastAPI service, without a trailing slash.
- `PRICEPATH_WRITE_TOKEN`: same random value configured as `API_WRITE_TOKEN` on the backend. Used only by the server-side sync function.
- `AI_EXPLAIN_BRIDGE_TOKEN`: same random bridge secret configured on Render. Used only by server-side explanation requests.

After changing variables, redeploy the Vercel project.

## Security

The browser makes read-only API calls. Vercel serverless functions forward requests to Render using the private bridge token. Never put the token or Gemini API key in browser JavaScript, HTML, CSS, GitHub or a public `NEXT_PUBLIC_*` variable.

## Consumer features and server-side sources

- `/api/nonveg` retrieves date-stamped egg and broiler market cards. Eggs are shown as a suggested NECC-zone reference per egg; broiler rates are live-bird weight, never dressed-meat shop prices.
- `/api/ask` accepts an item-specific question and uses the matching dated price evidence. Produce questions go to Render's exact-series evidence service; poultry and Hyderabad shop snapshots use the authenticated Vercel-to-Render bridge.
- Render calls Google's Gemini Interactions API with the backend-only `GEMINI_API_KEY`. The prompt includes only the selected price evidence and the shopper's question. The Gemini request is stateless (`store: false`).
- If Gemini is unavailable or the free-tier rate limit is reached, PRICEPATH returns a clearly labelled rule-based explanation. It does not invent causes for price changes.
- The AI dialog is opened only from an individual price card and is rate-limited.
- Automatic appearance uses the visitor's local time and, when the visitor grants browser location permission, current weather from Open-Meteo. The Light and Dark choices are manual overrides and are saved in that browser.
- Fish rates link to the National Fisheries Development Board FMPIS dashboard. Fish values are market-, species-, size- and date-specific. Chicken and mutton shop-price links go to the local retailer-price source. These sources are not republished as national averages.
- The local shop-price cards show low, typical and high listed prices, shop counts and source update time. These are shop-set prices, separate from NECC egg guidance and live-bird broiler wholesale references.

## AI provider and free-tier note

Gemini free-tier availability and request limits are controlled by Google and can change. Google may use content submitted on the free tier to improve its products. PRICEPATH sends only the relevant price evidence and the question; do not include personal or sensitive information in shopper questions.
