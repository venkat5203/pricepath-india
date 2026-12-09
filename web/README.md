# PRICEPATH India — Vercel dashboard

This folder contains the static public dashboard. It reads from the FastAPI service; it does not contain database credentials or the backend write token.

## Required Vercel environment variables

- `PRICEPATH_API_BASE_URL`: public HTTPS URL of the FastAPI service, without a trailing slash.
- `PRICEPATH_WRITE_TOKEN`: same random value configured as `API_WRITE_TOKEN` on the backend. It is used only by the server-side `/api/sync` function and is never sent to browser JavaScript.

After changing variables, redeploy the Vercel project.

## Security

The browser makes read-only API calls. The Vercel serverless sync proxy adds the write token server-side. Never put the token in HTML, CSS, browser JavaScript or a public `NEXT_PUBLIC_*` variable.

## Consumer features and server-side sources

- /api/nonveg retrieves date-stamped egg and broiler market cards from Egg & Chicken Rates. It caches the publisher response briefly. Eggs are shown as a suggested NECC-zone reference per egg; broiler rates are live-bird weight, never dressed-meat shop prices.
- /api/ask accepts an item-specific question and uses the matching PRICEPATH evidence. It calls Vercel AI Gateway server-side using the deployment OIDC token when available, or AI_GATEWAY_API_KEY if one is configured. AI_GATEWAY_MODEL defaults to openai/gpt-5.4-mini. No AI credential is placed in browser JavaScript.
- The AI dialog is opened only from an individual price card. The route rate-limits questions, limits prompt/history size, uses store: false, and returns a clearly labelled evidence-based fallback if the model connection is unavailable.
- Automatic appearance uses the visitor's local time and, when the visitor grants browser location permission, current weather from Open-Meteo. The Light and Dark choices are manual overrides and are saved in that browser.
- Fish rates link to the National Fisheries Development Board FMPIS dashboard. Fish values are market-, species-, size- and date-specific. Chicken and mutton shop-price links go to the local retailer-price source. These two sources are not republished as PRICEPATH national averages.

The browser calls only the read-only public endpoints. Poultry parsing and AI credentials remain on the Vercel server side.

- The config endpoint reports only whether Vercel OIDC/API authentication is available; it does not claim that model inference is activated. Vercel AI Gateway can return customer_verification_required until the team has a valid payment method on file. The on-demand dialog explains this requirement and links to Vercel's billing/pricing page. PRICEPATH does not create a payment method, buy credits, or enable auto top-up.
- For produce cards, /api/ask reads observed prices directly and matches the selected commodity, geography, price type, source, market level, unit and exact report dates before sending evidence to the model. Retail and wholesale records are never blended into one series.

- /api/nonveg also reads the current Hyderabad retail shop-price summaries for white eggs, chicken curry cut and mutton curry cut from Hood. It shows low, typical and high listed prices, shop counts and source update time. These are shop-set prices, separate from NECC egg guidance and live-bird broiler wholesale references.
- Shop-price cards open the AI assistant with the exact low/typical/high snapshot and shop count. The assistant explicitly states when the source has no historical series and therefore cannot prove an increase or its cause.
