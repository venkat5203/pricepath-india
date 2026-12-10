import test from "node:test";
import assert from "node:assert/strict";
import { normalizeMarketRecords, parseArrivalDate } from "../web/lib/market-prices.js";

const now = new Date("2026-12-10T12:00:00+05:30");

test("parses AGMARKNET day/month/year dates without locale ambiguity", () => {
  assert.equal(parseArrivalDate("10/12/2026"), "2026-12-10");
  assert.equal(parseArrivalDate("31/11/2026"), null);
  assert.equal(parseArrivalDate("2026-12-10"), null);
});

test("normalises a nearby Rythu Bazaar report from rupees per quintal to rupees per kg", () => {
  const records = [{
    state: "Telangana",
    district: "Ranga Reddy",
    market: "Vanasthalipuram,RBZ",
    commodity: "Tomato",
    variety: "Other",
    grade: "FAQ",
    arrival_date: "10/12/2026",
    min_price: "1500",
    max_price: "2500",
    modal_price: "2000",
  }];
  const [item] = normalizeMarketRecords(records, { now });
  assert.equal(item.displayName, "Tomato");
  assert.equal(item.market, "Vanasthalipuram Rythu Bazaar");
  assert.equal(item.reportDate, "2026-12-10");
  assert.equal(item.minPricePerKg, 15);
  assert.equal(item.modalPricePerKg, 20);
  assert.equal(item.maxPricePerKg, 25);
  assert.equal(item.originalUnit, "quintal");
  assert.equal(item.sourceKind, "agmarknet-rbz");
});

test("excludes stale, non-Rythu, non-local and non-vegetable records", () => {
  const records = [
    { district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Tomato", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { district:"Ranga Reddy", market:"Shankarapally APMC", commodity:"Tomato", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { district:"Khammam", market:"Khammam,RBZ", commodity:"Tomato", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Tomato", arrival_date:"01/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Rice", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Onion", arrival_date:"10/12/2026", min_price:2500, max_price:2000, modal_price:2200 },
  ];
  const result = normalizeMarketRecords(records, { now });
  assert.equal(result.length, 1);
  assert.equal(result[0].displayName, "Tomato");
});

test("retains the reported variety and grade for like-for-like comparison", () => {
  const records = [
    { district:"Hyderabad", market:"Alwal,RBZ", commodity:"Tomato", variety:"Deshi", grade:"FAQ", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { district:"Hyderabad", market:"Alwal,RBZ", commodity:"Tomato", variety:"Other", grade:"FAQ", arrival_date:"10/12/2026", min_price:1100, max_price:2100, modal_price:1600 },
  ];
  const result = normalizeMarketRecords(records, { now });
  assert.equal(result.length, 2);
  assert.deepEqual(result.map((item) => item.variety).sort(), ["Deshi", "Other"]);
});


test("normalises source-specific vegetable spellings used by Telangana markets", () => {
  const records = [
    { district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Cucumbar(Kheera)", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Ridgeguard(Tori)", arrival_date:"10/12/2026", min_price:2000, max_price:3000, modal_price:2500 },
  ];
  const result = normalizeMarketRecords(records, { now });
  assert.deepEqual(result.map((item) => item.displayName).sort(), ["Cucumber", "Ridge gourd"]);
});
