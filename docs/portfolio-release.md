# Daily Basket — portfolio release notes

Live application: https://pricepath-india-web.vercel.app

## Business question
How can households understand changes in everyday food prices and make informed purchasing decisions?

## Architecture
Published sources -> Python ingestion and validation -> SQLite locally / PostgreSQL in production -> FastAPI analytics -> Vercel consumer interface. Gemini explanations are optional; numerical historical comparisons use deterministic calculations.

## Analytical methods
- Compare only matching commodity, geography, source, unit and price type.
- Calculate dated percentage changes, rolling historical means, population standard deviations and z-scores.
- Flag spikes and drops using z-score or seven-day percentage thresholds. Deal scores are descriptive, not predictions.
- Preserve source dates and distinguish national retail averages, wholesale market references and named local shop listings.

## Interview demonstration
1. Select a location and inspect reported prices and source dates.
2. Open a national retail price card and ask about its historical movement.
3. Open smart deals to compare recent retail observations against their historical baseline.
4. Explain data quality, missing observations and why price history alone cannot establish causality.

## Operations and limitations
The local Windows scheduled refresh is a fallback requiring the computer to be online. GitHub-hosted market refresh has experienced upstream connection timeouts; independent cloud reliability is not established. Nationwide shop-level historical coverage is incomplete. Do not represent wholesale or national averages as individual shop quotations. CEDA data licensing must be resolved before commercial use.

## Verification
Run `python -m pytest -q` and `node --experimental-test-module-mocks --test tests-js/*.test.mjs` from the repository root. See README for setup and deployment. Production performance depends on network and backend availability.
