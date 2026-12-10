# Consumer vegetable prices

## Local shop layer

The Hyderabad vegetable section reads the current public listings from Hood's vegetable-price page:

- Source: https://thehoodapp.in/price/vegetables
- Scope: participating Hyderabad shops that currently list each vegetable.
- Unit: normalized to ₹ per kg.
- Typical: median listed shop price.
- Range: lowest and highest listed prices.
- Coverage: an item is displayed only when at least three shops report it.
- Freshness: the date and update time from the source are displayed with the price.
- Delivery: displayed prices exclude delivery charges.

These are local retailer listings, not a guarantee of the exact price at every neighbourhood kirana shop. The low/high range is an observed listing range, not a promise that every shop sells at those amounts.

## Vegetable-market layer

Rythu Bazaar counter-level prices are not currently connected. The UI says so explicitly and does not reuse a wholesale mandi price as a consumer market price.

AGMARKNET (https://agmarknet.gov.in/) is linked as an official mandi-market reference. Mandi prices must remain labelled as wholesale/market-yard prices, not what a household necessarily pays at a Rythu Bazaar or kirana counter.

## Photos

Produce photos are stored under `web/assets/produce/`. `manifest.json` keeps the Commons source page, licence, creator and credit metadata for each downloaded asset. A missing or unsuitable photo falls back to an item-specific visual rather than showing an unrelated image.
