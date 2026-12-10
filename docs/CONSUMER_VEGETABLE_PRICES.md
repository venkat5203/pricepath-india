# Consumer vegetable prices

PRICEPATH separates prices by the place and type of report. A national average, a local retailer listing and a market-committee report are not interchangeable.

## Hyderabad-area local shop layer

- Source: [Hood vegetable shop listings](https://thehoodapp.in/price/vegetables)
- Scope: participating Hyderabad retailers that currently list each vegetable.
- Unit: ₹ per kg.
- Values: the publisher's typical listed price plus its low/high listing range and reporting-shop count.
- Freshness: source report date and update time are displayed.
- Important: these listings are a local retail snapshot, not a guarantee of the price at every kirana shop. Delivery may be extra.

## Rythu Bazaar market-report layer

- Source: [Government Open Data Platform — Current Daily Price of Various Commodities from Various Markets (Mandi)](https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi), sourced from AGMARKNET.
- Area: records for Hyderabad and Ranga Reddy districts where the market name is identified as Rythu Bazaar / RBZ.
- Example market name: Vanasthalipuram,RBZ.
- Fields: market, district, commodity, variety, grade, arrival/report date, minimum price, maximum price and modal price.
- Original unit: the government feed reports prices in ₹ per quintal.
- Display unit: PRICEPATH divides each min/modal/max value by 100 and displays ₹ per kg. The original values are retained in the response for traceability.
- Freshness: only reports no older than three days are displayed. The report date is shown on every card; the publisher's last update time is shown above the cards.
- Important: the modal value is the market-reported modal rate, not a guarantee of the exact price charged by every stallholder. It must not be labelled as a kirana price or as a wholesale APMC price.

The public data.gov.in API key used by the read-only feed is published in the dataset page metadata; no user-specific secret or paid API key is required. The Vercel endpoint caches the response briefly and shows a stale label when it has to use its last successful response.

## Wholesale layer

AGMARKNET APMC market-yard minimum, maximum and modal prices remain in the wholesale/market-yard view. They are not substituted into the consumer shop or Rythu Bazaar views.

## Data integrity rules

1. Never estimate a missing price or use an AI-generated number as a price.
2. Preserve the report date, market, district, variety/grade and original unit.
3. Compare like-for-like commodities and units only.
4. If a current local market report is missing, show that it is unavailable rather than silently showing an older or unrelated price.
5. Product pictures are illustrative; they are not evidence of the variety, grade or quality in a price report.


## Working-model behaviour

- A visitor can switch between local retailer listings and Rythu Bazaar reports, search by commodity, and filter the government reports to one of the four available Hyderabad-area bazaars.
- Where the same vegetable appears in both feeds on the latest matching report date, the local-shop card shows a compact range of Rythu Bazaar modal reports. This is a reference comparison only; grades, varieties, stall prices and retailer listings may differ.
- The **Refresh prices** action requests both publishers again. A failed refresh preserves the last successful report and marks it as stale; the dashboard never changes an old price into a current one.
- The "Ask about this price" action revalidates the selected source record and sends its report date, location, unit and source context to the explanation service. If model service is unavailable, the evidence-based answer remains available.
- Photographs link to the contributor and licence information. Where no reliable matching photo is available, the card uses a hand-drawn illustration that is clearly a visual aid rather than a source image.

The local shop snapshot and the government bazaar feed are refreshed independently. "Refresh complete" means each endpoint returned its latest available publisher data; it does not mean the publishers updated their prices at that moment.
