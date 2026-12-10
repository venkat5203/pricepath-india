# Location-specific food prices

RATEORA keeps a household retailer price separate from a wholesale or market-yard rate. The location selector starts at **Hyderabad, Telangana**. Visitors can choose any of India's 28 States and 8 Union Territories, then select a district/city from the published market list or type a location.

## Hyderabad retailer prices

- Source: [Hood vegetable shop listings](https://thehoodapp.in/price/vegetables).
- Scope: participating Hyderabad retailers that currently list each vegetable.
- Unit: INR per kg.
- Values: source-reported typical price, low/high listing range and participating-shop count.
- Freshness: report date and update time are displayed on the cards. Only reports up to three days old are accepted.
- AI behaviour: for a fresh matching Hyderabad vegetable listing, direct questions use the retailer price first. The answer identifies it as a participating-shop snapshot, not every kirana shop's guaranteed price.
- Fallback: when a fresh shop listing is unavailable, RATEORA checks Hyderabad's own current government market reports. It never silently substitutes Bengaluru, another district or an All-India average.

## Nationwide market reports

- Source: [Government Open Data Platform — Current Daily Price of Various Commodities from Various Markets (Mandi)](https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi), published through AGMARKNET by the Directorate of Marketing & Inspection, Ministry of Agriculture & Farmers Welfare.
- Scope: state, district, market, commodity, variety/grade and arrival/report date from the complete nationwide resource.
- Unit in the source: INR per quintal. RATEORA converts min/modal/max values to INR per kg by dividing by 100; the original values remain in the record.
- Price meaning: the modal value is a government-reported market rate. It is not a guaranteed consumer retail price or the exact rate at every stall/shop.
- Freshness: only commodity reports with arrival dates up to three days old are eligible for the live location query. Report date, market and district are shown with the price.
- Location rule: the AI filters to the selected State/UT and exact selected district. Bengaluru and Bengaluru South are not treated as the same place. If the selected location has no current record for an item, the answer says so; another city's price is never substituted.

## Nationwide snapshot refresh

The raw government endpoint is not reachable from the hosted Vercel/Render runtime in all regions. To avoid a server-side fetch failure, RATEORA publishes a complete validated data snapshot through GitHub Actions.

The refresh workflow runs at 08:30, 11:30, 14:30, 17:30 and 20:30 India Standard Time, Monday through Saturday, and can also be run manually. It fetches every source page, checks that the source update timestamp did not change during pagination, validates minimum/modal/maximum values and publishes the new snapshot atomically. The web API reads the published snapshot. The page's **Check latest data** button re-reads the latest deployed snapshot; it does not force the publisher to create a new price.

The snapshot captured on 10 December 2026 contained 13,386 source rows, 13,178 unique validated records, 28 reporting States/UTs, 441 districts and 1,289 markets. The selection menu still includes all 36 States/UTs, including places without current reports.

## AI answer rules

1. Identify the item from the shopper's question and use the visitor-selected location.
2. Prefer a fresh Hyderabad retailer listing for an available vegetable; otherwise use the matching same-location government market report.
3. In other cities, use only that location's matching market records until a verified local retailer source is connected.
4. Include the market/shop source, report date, unit and location in the evidence sent to Gemini.
5. Never estimate, interpolate or borrow another city's/national average price as a local quote.
6. If a market-yard modal rate is shown, call it a market rate—not a retail-shop price.
7. Product images are illustrative. They do not prove the price, variety, grade or quality.

## Separate market layers

AGMARKNET APMC, Rythu Bazaar and other market records remain market references. They are not substituted into retailer listings. Eggs, broiler live-bird quotes, dressed chicken prices, fish market rates and other category-specific prices retain their own source, unit and market-level limitations.
