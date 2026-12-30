# RATEORA - Product Completion Roadmap

RATEORA is an everyday food-price information product for Indian households. It should answer three simple questions first: **What does it cost today? How has it moved? What can I do about it?** The research view remains available for analysts, but it should never be required to understand a price.

## Current production baseline

- Consumer-first daily food-price page, retail/wholesale selector, search and per-item report dates.
- DoCA national retail and wholesale snapshots, with separate source and observation dates.
- CEDA/AGMARKNET upstream mandi prices and arrivals, kept distinct from consumer shop prices.
- Hyderabad local shop snapshots for eggs, dressed chicken curry cut and mutton curry cut, including low/typical/high prices, shop counts and update times.
- NECC-zone egg references and live-bird broiler market prices, labelled separately from shop prices.
- NFDB fish-market portal link and Telangana market directory. Fish prices are not yet ingested into RATEORA cards.
- On-demand, item-specific explanation dialog. Grocery questions are routed to Render's exact-series evidence service; poultry and local shop snapshots use a dedicated authenticated Vercel-to-Render bridge. Google Gemini is configured on Render; verify live inference and monitor the free-tier rate limits before wider launch.
- Automatic time/weather theme with manual Light and Dark overrides.
- Daily GitHub Actions source refresh, GitHub CI, Vercel production deployment and the existing Render API.
- Branding updated to RATEORA in the consumer UI; the current Vercel URL and technical repository/environment identifiers remain unchanged.

## Next milestones (priority order)

### 1. Finish launch readiness

- GEMINI_API_KEY is configured on the Render API service. Verify successful production answers and monitor Google AI Studio usage and free-tier limits; do not enable paid billing or automatic top-ups by default.
- Verify the official IP India wordmark and phonetic search for RATEORA in the relevant goods/services classes. A web search is not legal clearance.
- Register a preferred domain after the trademark check, attach it to Vercel, and retain the current Vercel URL as a redirect.
- Add privacy, terms, source methodology, contact and correction/report-an-issue pages.
- Run a full browser test on desktop and mobile in Light, Dark and Auto modes.

**Exit criteria:** a verified custom domain, clean deployment checks, successful live AI request, clear price-source labels, and no broken mobile layouts.

### 2. Expand daily-consumption coverage

- Ingest dated NFDB fish prices (market, species, size, unit and report date) into RATEORA rather than relying only on an external link.
- Add reliable local retail sources for milk, rice, atta, pulses, edible oil, vegetables and more daily-use staples.
- Expand local shop coverage beyond Hyderabad one city at a time, preserving each provider's source, shop count, unit and update timestamp.
- Keep national averages, mandi quotes, wholesale benchmarks and retailer selling prices in separate series.
- Add source freshness checks so an old quote is shown as old, never as today's price.

**Exit criteria:** a documented and repeatable source for each displayed price, current observation dates, unit checks and an explicit unavailable/stale state.

### 3. Build the household basket

- Let a visitor create a simple weekly basket: rice, atta, dal, oil, milk, vegetables, eggs and selected protein.
- Estimate the basket total only where the selected items have matching location, unit and date coverage.
- Compare this week's observed basket with the last comparable week and show which items account for the difference.
- Allow users to choose a city manually; precise location must stay optional.
- Add a shareable basket summary and a print-friendly view.

**Exit criteria:** a household can answer “How much will my regular weekly food basket cost?” without reading charts or opening the research view.

### 4. Make the AI genuinely useful

- The secure model proxy and exact-evidence path are implemented; verify that configured Gemini inference succeeds in production, then monitor free-tier usage and rate limits.
- Return answers with the exact item, market, unit, date and clickable sources. The explainer now uses the exact pair of dates displayed on the selected card, including matching wholesale dates when available.
- Separate confirmed observations from possible contributing factors and explain uncertainty in plain language.
- Give practical household options (compare the same cut/unit, check nearby shops, plan quantities, consider substitutes) without claiming these control market prices.
- Add feedback buttons for helpful/not helpful and track unsupported-cause incidents.
- Move rate limiting to a shared store before increasing public traffic; the current in-memory limit is not a global multi-instance limit.

**Exit criteria:** real model responses, source-grounded answers, tested rate limits, cost visibility and a clear fallback whenever AI is unavailable.

### 5. Production reliability and trust

- Add end-to-end browser tests for search, market tabs, price cards, AI dialog, local shop cards and source links.
- Test responsive layouts, keyboard access, contrast, reduced-motion settings and installable PWA behaviour.
- Monitor API errors, source failures, scheduled workflow outcomes and stale feeds.
- Add a source-status page and a visible last-updated timestamp for every price group.
- Document backup/restore, incident response, source terms and data-retention policies.

**Exit criteria:** repeatable CI checks, visible uptime/source health, a tested recovery procedure and a transparent data methodology.

## Not in scope until the consumer data is strong

- Do not call six-hour polling “live trading data”.
- Do not forecast household prices until enough clean, date-aligned history exists and backtests support it.
- Do not display a cause (weather, transport, demand, shortages or policy) without dated supporting evidence.
- Do not present a national benchmark as a shop quote or a live-bird rate as dressed-meat retail.
- Do not automate purchasing or make market/policy claims from correlation alone.

## Release sequence

1. Verified AI explanations and a visible cost / usage guardrail.
2. Fish plus additional daily-consumption sources, with dated market, species, size and unit records.
3. Shareable basket summary and local basket coverage after comparable city-level histories exist.
4. Privacy, accessibility, browser automation, monitoring and public-launch readiness.
5. Select and clear a permanent product name, then update the identity once rather than repeatedly rebranding.

## Research workbench recovery — 2026-12-25
- Recovered v0.4.0 research modules, tests, and CLI on the current RATEORA codebase.
- Reinstated exact source + market level + unit matching and fail-closed NARDL continuity.
- Validated IDP price field metadata and corrected wholesale quintal conversion; non-mass/unverified units excluded.
- Backfilled Telangana onion, exported observed data, and estimated the explicit continuous pre-gap window.
- Added optional research dashboard and date-range API/CLI, preserving the consumer app.
- See [the exploratory case study](TELANGANA_ONION_CASE_STUDY.md).
- Still open: independent historical-unit verification, robustness and structural break tests, Power BI .pbix, weather/fuel/supply evidence, fish/local expansion, AI live validation, monitoring, accessibility/mobile E2E, legal/trademark review and domain choice. No production deployment or purchase was made during recovery.
