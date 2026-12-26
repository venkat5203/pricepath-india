# RATEORA - Everyday Food Price Intelligence

**Everyday food-price intelligence for Indian households.**

RATEORA investigates the path from upstream market prices to retail prices and the resulting household cost impact. It is designed as a practical data analytics / data engineering / applied AI portfolio project, not as a stock-chart clone.

## What the current build does

- Ingests public Department of Consumer Affairs (DoCA) retail and wholesale price summary pages.
- Prefers the bearer-authenticated CEDA Data Portal v1 API when `CEDA_API_KEY` is configured; retains the older public AGMARKNET adapter as a fallback.
- Ingests market arrival quantities into a separate table, preserving the upstream-reported unit and refusing to guess a unit when the API does not expose one.
- Provides source coverage, freshness and exact-matchability audits so the user can see which datasets are suitable for which analyses.
- Normalizes only units that are verified from the source contract. The current CEDA Data Portal response schema does not declare a price or arrival unit, so those values stay unconverted and are kept out of cross-unit comparisons.
- Stores immutable source identifiers and retrieval times in Supabase PostgreSQL in production, with SQLite for local development and tests.
- Validates mandatory fields, positive prices and observation dates; rejected records are written to a quality-issue table.
- Calculates observed price trends and same-date retail/wholesale gaps only when product, geography, date, source and normalized units match.
- Provides an exploratory asymmetric pass-through regression when at least 30 matched observations exist.
- Provides a shopper-facing household basket builder with editable quantities, browser-local saved lists, and seven-/thirty-day cost comparisons using observed India retail prices only.
- Excludes stale current prices and calculates period changes only across close historical observations from the same commodity, geography, source, market level and unit; unmatched items are called out instead of being silently estimated.
- Generates rule-based alerts and investigation recommendations.
- Opens with a shopper-first question box: people ask why a food price changed in ordinary language; charts, detailed rows and source operations are kept in an optional research view.
- Builds a compact evidence packet from the selected price series, closely matched wholesale signals and exact-area mandi arrivals. The answer must say when the records are stale or insufficient.
- Routes on-demand grocery-price questions through the Render evidence API, which selects the exact source, unit and report dates shown on the card before generating an answer. The same backend supports the weekly briefing.
- Routes Vercel-sourced poultry and Hyderabad shop-price evidence through a separate authenticated server-to-server bridge; the Google Gemini key is never sent to browser code or stored on Vercel.
- Offers hosted Google Gemini Interactions API explanations when GEMINI_API_KEY is configured on Render, optional local Ollama for development, and a deterministic shopper-friendly evidence summary as a clearly labelled fallback. The AI must not invent causes that are not in the evidence.
- Includes an explicitly labelled synthetic data generator and event simulator for testing the event-driven path without pretending that generated records are real market observations.
- Serves a FastAPI API, a simple consumer-facing browser experience and a separate research view. The browser sync interaction returns immediately and reports each source's progress.

## Important analytical guardrails

1. **A retail–wholesale gap is not retailer profit.** It can include transport, storage, wastage, tax, quality, handling, timing and other differences.
2. **A price correlation is not causation.** The initial asymmetric model is an exploratory short-run regression, not a complete NARDL/causal model.
3. **Data coverage differs by source.** DoCA summary pages are all-India averages with selected historical comparison dates. CEDA Agri Market Data supplies upstream district/market aggregates, not matched retail prices at the same shop. Records are never joined just because the commodity name looks similar.
4. **The official sources are not tick-by-tick streams.** DoCA publishes daily monitoring snapshots. CEDA describes Agri Market Data as monthly updated; the API client displays the exact returned observation dates and does not relabel monthly data as live.
5. **Simulated means simulated.** Synthetic prices are labelled `SIMULATED` in the database, API and dashboard. They are useful to test system behaviour, not to make claims about Indian markets.
6. **Recommendations are not automatically executed.** The app creates proposed investigations and allows their status, observed post-action metric and outcome notes to be recorded. It does not change market prices, place purchase orders or execute financial transactions.

## Data sources

| Source | What RATEORA reads | Frequency / scope | Official documentation |
|---|---|---|---|
| Department of Consumer Affairs | All-India retail essential-commodity price summary | Daily publication; includes current and selected comparison dates | [Retail report](https://fcainfoweb.nic.in/Reports/DB/DBprices.aspx) · [Wholesale report](https://fcainfoweb.nic.in/Reports/DB/DBprices_W.aspx) · [Price Monitoring Division](https://consumeraffairs.gov.in/pages/price-monitoring-division) |
| CEDA Data Portal API (preferred when `CEDA_API_KEY` is set) | District-level Agri Market Data prices and quantities through the authenticated v1 API | CEDA describes this dataset as updated monthly; RATEORA displays each returned observation date | [API documentation](https://api.ceda.ashoka.edu.in/documentation/) · [Data Portal notes](https://ceda.ashoka.edu.in/data-portal/) · [API terms](https://ceda.ashoka.edu.in/api-terms-conditions/) |
| Legacy CEDA AGMARKNET API (fallback) | Historical Telangana mandi modal prices and arrival quantities | Source observations can be stale; the latest returned date is displayed | [Legacy API](https://agmarknet.ceda.ashoka.edu.in/api/) |
| MoSPI CPI API | Reserved for a later CPI context connector | Monthly; requires one-time user signup and short-lived access token | [CPI API manual](https://www.api.mospi.gov.in/API/CPI%20API%20User%20Manual.pdf) |

### Enable the authenticated CEDA Data Portal API

For production, add `CEDA_API_KEY` to the Render web service's Environment settings. The application sends it as an `Authorization: Bearer` header from the backend only. Do not put this key in Vercel, browser JavaScript, `.env.example`, GitHub or a public issue. When the key is present, RATEORA prefers the current CEDA Data Portal API; otherwise it continues using the legacy public AGMARKNET adapter.

The current API response schema does not declare the modal-price or arrival-quantity units. RATEORA stores those values separately from verified ₹/kg series until the publisher's unit definition can be confirmed. CEDA's Data Portal notes describe Agri Market Data as monthly updated, not tick-by-tick. The API terms currently allow non-commercial use only and require attribution and the CEDA logo; obtain separate written permission before commercial use.

### Why two different market feeds?

DoCA is useful for national retail and wholesale price monitoring. AGMARKNET/CEDA is useful for market-level mandi prices and can help investigate upstream agricultural movements. They have different granularity, measurement units and reporting processes. RATEORA retains those distinctions and only calculates matched comparisons where the records are genuinely comparable.

## Product positioning

See [Competitive Positioning](docs/COMPETITIVE_POSITIONING.md) for how RATEORA differs from financial charting, economic indicator and retail price-monitoring platforms, and what would make later releases more defensible.

### Activate Google Gemini explanations

Add GEMINI_API_KEY to the Render API service Environment only. GEMINI_MODEL is configurable there and defaults to gemini-3.5-flash-lite. Do not put the Google Gemini key in Vercel, browser JavaScript, source control or a public issue.

AI_EXPLAIN_BRIDGE_TOKEN is a separate random server-to-server secret configured on both Render and Vercel. It authenticates the Vercel function when it forwards a selected price card to the Render evidence service. It is not a Gemini model credential and does not incur model usage.

The Google Gemini Interactions request uses store:false so the request and response are not retained as a server-side interaction. When GEMINI_API_KEY is absent or the provider is unavailable, the application returns a factual, clearly labelled fallback. No key or model-generated answer is fabricated.

## Architecture

```text
DoCA retail + wholesale pages           CEDA / AGMARKNET API
             |                                     |
             +---------------+---------------------+
                             |
                    Source adapters
                             |
                 Parse + unit normalization
                             |
                Validation + data-quality log
                             |
         Supabase PostgreSQL (production) / SQLite (local)
                             |
              +--------------+---------------+
              |              |               |
        Trend analysis   Asymmetry model   Basket impact
              |              |               |
              +--------------+---------------+
                             |
                 Rule-based risk / alert engine
                             |
             Proposed investigation + audit trail
                             |
             FastAPI JSON service + browser UI
                             |
                 Shopper question endpoint
                             |
          Google Gemini Interactions / local Ollama / fallback
                             |
             Optional Streamlit research view

      Separate synthetic event simulator (all rows labelled SIMULATED)
```

## Repository layout

```text
pricepath-india/
├── pricepath/
│   ├── api.py
│   ├── cli.py
│   ├── config.py
│   ├── db.py
│   ├── pipeline.py
│   ├── simulator.py
│   ├── sources/
│   │   ├── ceda.py
│   │   ├── ceda_portal.py
│   │   ├── doca.py
│   │   └── units.py
│   └── services/
│       ├── analytics.py
│       └── explainer.py
├── dashboard/app.py
├── docs/
│   ├── RESEARCH_METHODOLOGY.md
│   └── DEVELOPMENT_ROADMAP.md
├── tests/
├── data/
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── start.ps1
└── README.md
```

## Run on Windows 11 (PowerShell)

From the `pricepath-india` project folder:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\start.ps1
```

The script creates `.venv`, installs requirements, copies `.env.example` to `.env` when needed, starts the API and synthetic event simulator in background windows, and starts the dashboard in the current terminal.

Open:

- Dashboard: http://localhost:8501
- API health: http://localhost:8000/health
- Interactive API documentation: http://localhost:8000/docs

To stop, close the API and simulator PowerShell windows and stop Streamlit with `Ctrl+C`.

### Manual startup

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python -m pricepath.cli init
python -m pricepath.cli seed-demo --days 730
```

Terminal 1:

```powershell
python -m uvicorn pricepath.api:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
python -m pricepath.cli simulate --interval 10
```

Terminal 3:

```powershell
python -m streamlit run dashboard/app.py --server.port 8501
```

## Run with Docker

```bash
cp .env.example .env
docker compose up --build
```

Open http://localhost:8501 and http://localhost:8000/docs. SQLite is persisted in `./data/`.

## Verification runbook

### 1. Verify API and database

```powershell
Invoke-RestMethod http://localhost:8000/health
```

Expected: `status = ok` and a positive observation count after demo seeding.

### 2. Verify data provenance

```powershell
Invoke-RestMethod http://localhost:8000/filters | ConvertTo-Json -Depth 5
Invoke-RestMethod "http://localhost:8000/prices?source=simulated&commodity=Onion&limit=10" | ConvertTo-Json -Depth 5
```

Synthetic records must show `source = SIMULATOR`, `is_simulated = true` and a synthetic quality label.

### 3. Trigger a controlled synthetic event

```powershell
$body = @{ commodity = "Onion"; shock_pct = 0.25 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/demo/event -ContentType "application/json" -Body $body
```

This inserts a simulated event and runs the simulated-data alert/action rules. It does not alter official data.

### 4. Fetch official public sources

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/sync
```

Then inspect source runs:

```powershell
Invoke-RestMethod http://localhost:8000/sources/runs | ConvertTo-Json -Depth 6
```

The DoCA retail, DoCA wholesale and CEDA adapters fail independently. A failed upstream source is recorded with its error and a data-quality issue; the rest of the application remains available. The public CEDA service can be intermittently unavailable or change its response schema, so verify the latest source-run status rather than assuming a successful import.

### 5. Inspect alerts and recommendations

```powershell
Invoke-RestMethod http://localhost:8000/alerts | ConvertTo-Json -Depth 6
Invoke-RestMethod http://localhost:8000/actions | ConvertTo-Json -Depth 6
```

The default alert rule checks for an observed price increase of at least 10% against the latest available observation at or before approximately 30 days earlier. It may not fire when a source has insufficient history. Synthetic event alerts are stored separately and explicitly flagged as simulated; they never mix into observed-data analysis.

### 6. Inspect data-quality issues

```powershell
Invoke-RestMethod http://localhost:8000/quality/issues | ConvertTo-Json -Depth 6
```

### 7. Run automated tests

```powershell
pytest -q
```

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Service and row count |
| GET | `/filters` | Available commodities, geographies and types |
| GET | `/prices` | Normalized observations |
| GET | `/analytics/series` | Series summaries |
| GET | `/analytics/coverage` | Source coverage, observation freshness and arrival coverage |
| GET | `/analytics/matchability` | Exact retail/wholesale match audit and sample sufficiency |
| GET | `/market-arrivals` | Market-arrival quantities stored separately from prices |
| GET | `/analytics/spreads` | Matched retail/wholesale differences |
| GET | `/analytics/asymmetry` | Exploratory pass-through regression |
| GET | `/analytics/explain` | Plain-language price answer using matched evidence; Google Gemini, local Ollama or clearly labelled fallback |
| POST | `/analytics/basket` | User-defined basket expenditure comparison |
| POST | `/sync` | Queue a public-source refresh and return immediately (202); one active job and a 10-minute cooldown are enforced |
| GET | `/sync/status/{sync_id}` | Show per-source queued/running/success/failed status, row counts and observation dates |
| POST | `/demo/event` | Insert one synthetic shock event |
| GET | `/alerts` | Alert log |
| GET | `/actions` | Proposed action and outcome log |
| PATCH | `/actions/{id}` | Update action status and outcome notes |
| GET | `/sources/runs` | Ingestion observability |
| GET | `/metrics` | Record counts, failed runs, quality issues and mean ingestion duration |
| GET | `/quality/issues` | Data-quality exceptions |

### Hosted AI explanations

For the hosted app, add `GEMINI_API_KEY` to the Render API service environment. Keep it on the backend only; never place it in Vercel browser variables, JavaScript, GitHub or `.env.example`. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite` and can be changed in Render. The selected Gemini model has a free tier with usage limits; verify the current limits in Google AI Studio. Google's free tier may use submitted content to improve its products, so send only the price evidence and shopper question, not personal or sensitive information. The app sends only the selected evidence packet and the shopper's question; the model is instructed to write a short answer and not invent causes. If the key is absent or the AI request fails, the app shows a factual, rule-based summary and labels it as such.

For local development, install [Ollama](https://ollama.com/), pull a small local model (for example `ollama pull llama3.2:3b`), then set `OLLAMA_ENABLED=true` in `.env`. This local option is not used by the hosted Render service.

See [the research methodology](docs/RESEARCH_METHODOLOGY.md) for hypotheses, metrics, matching rules and statistical guardrails, [the development roadmap](docs/DEVELOPMENT_ROADMAP.md) for staged releases, and [the v0.2 update guide](docs/V0.2_UPDATE_GUIDE.md) for upgrade and source-verification commands.

## Next engineering milestones

1. Expand source coverage and add the DoCA daily report archive where accessible.
2. Build an explicit product/variety/grade concordance between AGMARKNET and retail commodities.
3. Add arrival quantities, weather and transport/fuel context as separate explanatory variables.
4. Add robust econometrics: unit-root/cointegration diagnostics, NARDL or asymmetric ECM, lag selection, seasonality and confidence intervals.
5. Add reproducible research notebooks and a Power BI report.
6. Add a consumer price basket editor and a business procurement-cost workbench.
7. Add model monitoring, alert calibration and a documented backtest.

## License and attribution

This project code is intended as a portfolio/research scaffold. Check each source's current terms, attribution and reuse conditions before redistributing raw source data. The application stores source references and retrieval metadata; it does not bundle official raw datasets.


## Release 0.5 updates

- CEDA parser maps the live legacy API's state and commodity metadata aliases (`census_state_id`, `census_state_name`, `commodity_disp_name`) and price/arrival aliases (`t`, `p_modal`, `p_min`, `p_max`, `qty`).
- Commodity resolution prefers exact names and only allows a partial match when unambiguous.
- Arrival quantities are persisted in `market_arrivals`, never mixed into `price_observations`.
- `GET /analytics/coverage`, `GET /analytics/matchability` and `GET /market-arrivals` expose data readiness.
- DoCA report parsing rejects missing report dates or historical date anchors instead of substituting approximate dates.
- The Streamlit dashboard displays source-level date coverage, market arrivals and pair-matchability.

### Current v0.6 work

- Adds the bearer-authenticated CEDA Data Portal v1 connector for Telangana district-level price and quantity records; the legacy public API remains the fallback when the key is absent.
- Adds immediate-return background sync jobs and `GET /sync/status/{sync_id}` so the browser can show each source as queued, running, successful or failed with saved-row counts and observation dates.
- Starts a consumer-first browser experience with natural-language price questions; the analyst dashboard remains available under Research view.
- Adds a backend-only Google Gemini Interactions API adapter, a per-client question limit and an evidence-only prompt. AI remains off until `GEMINI_API_KEY` is added to Render.
- Reworks the browser dashboard with a forest-green, terracotta, harvest-gold and muted-plum research palette, plain-language definitions for retail/wholesale/mandi observations, and an independent unit filter.
- Keeps CEDA v1 source units unconverted until the provider declares them; a separate unit view prevents mixing unknown values with normalized ₹/kg lines.
- CEDA API keys are stored only in the Render service environment as `CEDA_API_KEY`; they are never sent to Vercel or browser code.

The production integration was verified against the public legacy CEDA API on 9 December 2026. Its live response uses `census_state_id`, `census_state_name`, `commodity_disp_name`, `p_modal`, `p_min`, `p_max` and `qty`; the connector maps these fields explicitly. A sampled Telangana onion query returned data through 30 October 2025, so CEDA observations must be presented as the latest available historical data—not as real-time prices. Check `/sources/runs`, `/analytics/coverage` and `/analytics/matchability` after every sync to verify the latest upstream date and matchable series.

## Historical research workbench (recovered from PRICEPATH v0.4.0)

The new research routes are separate from the shopper price cards. Use a local
SQLite database for historical backfill until source capacity and unit mappings
are verified. The first case study targets Telangana onion prices.

```powershell
$env:DATABASE_URL=""
$env:DATABASE_PATH="./data/research.db"
$env:AUTO_SYNC_ON_START="false"
$env:SEED_DEMO_DATA="false"
python -m pricepath.cli backfill-idp --state Telangana
python -m pricepath.cli export-powerbi --output ./exports
python -m uvicorn pricepath.api:app --host 127.0.0.1 --port 8000
```

Run Streamlit with the same API URL to open the advanced research panel, or call:
- `GET /analytics/nardl?commodity=Onion&geography=Telangana`
- `GET /analytics/recovery?commodity=Onion&geography=Telangana`

NARDL requires at least 60 continuous monthly observations in a single matched
source, market level and unit. A missing month, incomparable series or invalid
price is not silently imputed. India Data Portal resources do not publish a unit
column; the current commodity mapping is provisional, not publication validation.
See [methodology](docs/NARDL_METHODOLOGY.md) and [case-study template](docs/FIRST_CASE_STUDY_TEMPLATE.md).

**Recovery correction (2026-12-25):** Current IDP datastore field metadata reports retail Rs/Kg and state wholesale Rs/Qtl. Wholesale mass prices are divided by 100 before matching; unknown, non-kg, or missing/conflicting unit metadata is excluded. This supersedes any older unit-mapping guidance above. Commodity-specific historical units still require independent verification before publication.

The classical PSS bounds test uses nonrobust covariance with the tabulated asymptotic reference distribution; HAC covariance is retained for the symmetry Wald tests. An explicit sample range does not fill missing months, and the requested range remains visible in the result.
