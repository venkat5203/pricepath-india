import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const testDirectory = dirname(fileURLToPath(import.meta.url));
const appSource = readFileSync(resolve(testDirectory, "../web/app.js"), "utf8");
const helperStart = appSource.indexOf("function medianNumber(values) {");
const helperEnd = appSource.indexOf("\nfunction renderVegetableMarketCard", helperStart);
assert.ok(helperStart >= 0 && helperEnd > helperStart, "market grouping helper exists");

const helperSource = appSource.slice(helperStart, helperEnd);
const imageSlug = (value) => String(value || "").toLowerCase()
  .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const groupMarketRowsByCommodity = new Function(
  "imageSlug",
  helperSource + "\nreturn groupMarketRowsByCommodity;",
)(imageSlug);

test("market cards show one card per vegetable and preserve market-level reports", () => {
  const rows = [
    { id:"t1", slug:"tomato", displayName:"Tomato", commodity:"Tomato", state:"Telangana", district:"Hyderabad", market:"Rythu Bazar A", reportDate:"2026-12-10", modalPricePerKg:30, minPricePerKg:20, maxPricePerKg:40 },
    { id:"t2", slug:"tomato", displayName:"Tomato", commodity:"Tomato", state:"Telangana", district:"Hyderabad", market:"Rythu Bazar A", reportDate:"2026-12-10", modalPricePerKg:40, minPricePerKg:25, maxPricePerKg:50 },
    { id:"t3", slug:"tomato", displayName:"Tomato", commodity:"Tomato", state:"Telangana", district:"Hyderabad", market:"Rythu Bazar B", reportDate:"2026-12-10", modalPricePerKg:32, minPricePerKg:26, maxPricePerKg:38 },
    { id:"t4", slug:"tomato", displayName:"Tomato", commodity:"Tomato", state:"Telangana", district:"Hyderabad", market:"Rythu Bazar C", reportDate:"2026-12-10", modalPricePerKg:36, minPricePerKg:29, maxPricePerKg:43 },
    { id:"o1", slug:"onion", displayName:"Onion", commodity:"Onion", state:"Telangana", district:"Hyderabad", market:"Rythu Bazar A", reportDate:"2026-12-10", modalPricePerKg:28, minPricePerKg:20, maxPricePerKg:35 },
    { id:"o2", slug:"onion", displayName:"Onion", commodity:"Onion", state:"Telangana", district:"Hyderabad", market:"Rythu Bazar B", reportDate:"2026-12-10", modalPricePerKg:31, minPricePerKg:24, maxPricePerKg:39 },
    { id:"old", slug:"onion", displayName:"Onion", commodity:"Onion", state:"Telangana", district:"Hyderabad", market:"Old market", reportDate:"2026-12-09", modalPricePerKg:18, minPricePerKg:15, maxPricePerKg:22 },
  ];

  const grouped = groupMarketRowsByCommodity(rows);
  assert.equal(grouped.length, 2, "one visible card per commodity");
  const tomato = grouped.find((row) => row.slug === "tomato");
  assert.equal(tomato.marketCount, 3);
  assert.equal(tomato.reportCount, 4);
  assert.equal(tomato.modalPricePerKg, 35, "market medians receive equal weight");
  assert.deepEqual(tomato.marketReportIds.sort(), ["t1", "t2", "t3", "t4"]);

  const onion = grouped.find((row) => row.slug === "onion");
  assert.equal(onion.marketCount, 2);
  assert.equal(onion.reportCount, 2, "older reports are not mixed into the latest card");
});
