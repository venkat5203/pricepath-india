import { mock } from "node:test";
import fixture from "./fixtures/market-snapshot.json" with { type: "json" };
mock.module(new URL("../web/data/market_prices_latest.json", import.meta.url).href, { defaultExport: fixture });
mock.timers.enable({ apis: ["Date"], now: new Date("2026-12-10T12:00:00+05:30") });
import test from "node:test";
import assert from "node:assert/strict";
const {
  normalizeMarketRecords,
  parseArrivalDate,
  canonicalState,
  INDIA_STATES_AND_UTS,
  getFoodMarketRecords,
} = await import("../web/lib/market-prices.js");

const now = new Date("2026-12-10T12:00:00+05:30");

test("parses AGMARKNET day/month/year dates without locale ambiguity", () => {
  assert.equal(parseArrivalDate("10/12/2026"), "2026-12-10");
  assert.equal(parseArrivalDate("31/11/2026"), null);
  assert.equal(parseArrivalDate("2026-12-10"), null);
});

test("normalises a Rythu Bazaar quote from rupees per quintal to rupees per kg", () => {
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
  assert.equal(item.marketType, "Rythu Bazaar");
  assert.equal(item.reportDate, "2026-12-10");
  assert.equal(item.minPricePerKg, 15);
  assert.equal(item.modalPricePerKg, 20);
  assert.equal(item.maxPricePerKg, 25);
  assert.equal(item.originalUnit, "quintal");
  assert.equal(item.sourceKind, "agmarknet-market");
});

test("keeps fresh vegetable quotes across market types and filters stale/invalid reports", () => {
  const records = [
    { state:"Telangana", district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Tomato", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { state:"Telangana", district:"Ranga Reddy", market:"Shankarpally APMC", commodity:"Tomato", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { state:"Telangana", district:"Khammam", market:"Khammam APMC", commodity:"Tomato", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { state:"Telangana", district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Tomato", arrival_date:"01/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { state:"Telangana", district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Rice", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { state:"Telangana", district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Onion", arrival_date:"10/12/2026", min_price:2500, max_price:2000, modal_price:2200 },
  ];
  const result = normalizeMarketRecords(records, { now });
  assert.equal(result.length, 3);
  assert.deepEqual(result.map((item) => item.district).sort(), ["Khammam", "Ranga Reddy", "Ranga Reddy"]);
  assert.ok(result.every((item) => item.sourceKind === "agmarknet-market"));
});

test("retains variety and grade for like-for-like market comparison", () => {
  const records = [
    { state:"Telangana", district:"Hyderabad", market:"Alwal,RBZ", commodity:"Tomato", variety:"Deshi", grade:"FAQ", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { state:"Telangana", district:"Hyderabad", market:"Alwal,RBZ", commodity:"Tomato", variety:"Other", grade:"FAQ", arrival_date:"10/12/2026", min_price:1100, max_price:2100, modal_price:1600 },
  ];
  const result = normalizeMarketRecords(records, { now });
  assert.equal(result.length, 2);
  assert.deepEqual(result.map((item) => item.variety).sort(), ["Deshi", "Other"]);
});

test("normalises source-specific vegetable spellings used by Telangana markets", () => {
  const records = [
    { state:"Telangana", district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Cucumbar(Kheera)", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
    { state:"Telangana", district:"Ranga Reddy", market:"Vanasthalipuram,RBZ", commodity:"Ridgeguard(Tori)", arrival_date:"10/12/2026", min_price:2000, max_price:3000, modal_price:2500 },
  ];
  const result = normalizeMarketRecords(records, { now });
  assert.deepEqual(result.map((item) => item.displayName).sort(), ["Cucumber", "Ridge gourd"]);
});

test("canonicalises state aliases and offers all Indian states and union territories", () => {
  assert.equal(canonicalState("Keralam"), "Kerala");
  assert.equal(canonicalState("Chattisgarh"), "Chhattisgarh");
  assert.equal(canonicalState("NCT of Delhi"), "Delhi");
  assert.equal(canonicalState("Pondicherry"), "Puducherry");
  assert.ok(INDIA_STATES_AND_UTS.includes("Ladakh"));
  assert.ok(INDIA_STATES_AND_UTS.includes("Lakshadweep"));
  assert.equal(INDIA_STATES_AND_UTS.length, 36);
});

test("filters a Karnataka city to exact Bengaluru market records only", () => {
  const records = [
    { state:"Karnataka", district:"Bengaluru", market:"Bengaluru APMC", commodity:"Tomato", arrival_date:"10/12/2026", min_price:2000, max_price:4000, modal_price:3000 },
    { state:"Karnataka", district:"Bengaluru South", market:"Ramanagara APMC", commodity:"Tomato", arrival_date:"10/12/2026", min_price:2500, max_price:4500, modal_price:3500 },
    { state:"Telangana", district:"Hyderabad", market:"Erragadda RBZ", commodity:"Tomato", arrival_date:"10/12/2026", min_price:1000, max_price:2000, modal_price:1500 },
  ];
  const result = normalizeMarketRecords(records, { state:"Karnataka", district:"Bengaluru", now });
  assert.equal(result.length, 1);
  assert.equal(result[0].state, "Karnataka");
  assert.equal(result[0].district, "Bengaluru");
  assert.equal(result[0].modalPricePerKg, 30);
});

test("published nationwide snapshot contains exact Hyderabad and Bengaluru city records", () => {
  const rows = getFoodMarketRecords({ now }).items;
  const hyderabadTomato = rows.filter((item) =>
    item.state === "Telangana" && item.district === "Hyderabad" && item.displayName === "Tomato"
  );
  const bengaluruOnion = rows.filter((item) =>
    item.state === "Karnataka" && item.district === "Bengaluru" && item.displayName === "Onion"
  );
  assert.ok(hyderabadTomato.length > 0);
  assert.ok(bengaluruOnion.length > 0);
  assert.ok(hyderabadTomato.every((item) => item.state === "Telangana" && item.district === "Hyderabad"));
  assert.ok(bengaluruOnion.every((item) => item.state === "Karnataka" && item.district === "Bengaluru"));
});

const { default: marketHandler } = await import("../web/api/vegetable-market.js");
test("market API scopes payload by state while retaining national location catalog", async () => {
  async function request(state) {
    let body;
    const response = { setHeader() {}, status(code) { assert.equal(code, 200); return this; }, json(value) { body = value; } };
    await marketHandler({ method: "GET", query: { state } }, response);
    return body;
  }
  const full = await request("");
  const local = await request("Telangana");
  assert.equal(local.selectedState, "Telangana");
  assert.deepEqual(local.items, full.items.filter(row => row.state === "Telangana"));
  assert.deepEqual(local.locations, full.locations);
  assert.equal(local.sourceRecordCount, full.sourceRecordCount);
  assert.ok(JSON.stringify(local).length < JSON.stringify(full).length);
  const missing = await request("Unknown state");
  assert.equal(missing.items.length, 0);
});
