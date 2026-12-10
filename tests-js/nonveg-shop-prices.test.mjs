import test from "node:test";
import assert from "node:assert/strict";
import { parseHoodCard } from "../web/lib/nonveg.js";

const now = new Date("2026-12-10T19:15:00+05:30");
const eggsPage = {
  id: "hood-eggs",
  itemType: "eggs",
  unit: "dozen",
  url: "https://thehoodapp.in/price/eggs",
  meaning: "Retail egg selling prices across live local shops.",
};
const chickenPage = {
  id: "hood-chicken",
  itemType: "chicken",
  unit: "kg",
  url: "https://thehoodapp.in/price/chicken",
  meaning: "Retail chicken selling prices across live local shops.",
};

function dataset(date = "2026-12-10") {
  return '<script type="application/ld+json">' + JSON.stringify({
    "@context": "https://schema.org",
    "@graph": [{
      "@type": "Dataset",
      "dateModified": date + "T13:48:48.061Z",
      "temporalCoverage": date,
      "spatialCoverage": { "@type": "Place", "name": "Hyderabad, Telangana, India" }
    }]
  }) + "</script>";
}

const eggRows = [
  ["Fine chicken egg market", "/store/fine-chicken-egg-market", "Bowenpally · White Eggs", 74, 185],
  ["Premium Chicken and Meatmart", "/store/premium-chicken-and-meatmart", "Shaikpet · White Eggs", 84, 210],
  ["A1 Mutton and Chicken", "/store/a1-mutton-and-chicken", "Shaikpet · White Eggs", 88, 220],
].map(([name, href, area, dozen, tray]) =>
  '<tr><td><a href="' + href + '">' + name + '</a><span>' + area
    + '</span></td><td><span>₹' + dozen + '</span><span>₹' + tray
    + ' for <span>30 piece</span></span></td></tr>'
).join("");

const validEggPage = dataset()
  + '<details id="white"><summary><h3>White eggs (farm)'
  + '<span>₹74 – ₹88 per dozen · typical ₹84 · 3 shops</span></h3></summary>'
  + '<table><tbody>' + eggRows + '</tbody></table></details>';

test("parses named Hyderabad egg shops, their own per-dozen rates and pack prices", () => {
  const [item] = parseHoodCard(eggsPage, validEggPage, { now });
  assert.equal(item.commodity, "White eggs (farm)");
  assert.equal(item.reportDate, "2026-12-10");
  assert.equal(item.lowest, 74);
  assert.equal(item.typical, 84);
  assert.equal(item.highest, 88);
  assert.equal(item.shopCount, 3);
  assert.equal(item.isRetailPrice, true);
  assert.equal(item.priceLayer, "local_shop_retail");
  assert.deepEqual(item.shops.map((shop) => shop.name), [
    "Fine chicken egg market",
    "Premium Chicken and Meatmart",
    "A1 Mutton and Chicken",
  ]);
  assert.equal(item.shops[0].area, "Bowenpally");
  assert.equal(item.shops[0].price, 74);
  assert.equal(item.shops[0].priceUnit, "dozen");
  assert.equal(item.shops[0].packPrice, 185);
  assert.equal(item.shops[0].packQuantity, 30);
  assert.equal(item.shops[0].storeUrl, "https://thehoodapp.in/store/fine-chicken-egg-market");
});

test("parses separate chicken products and actual named shop listings", () => {
  const html = dataset()
    + '<details id="curry-cut"><summary><h3>Chicken curry cut (skinless)'
    + '<span>₹230 – ₹400 per kg · typical ₹300 · 3 shops</span></h3></summary>'
    + '<table><tbody>'
    + '<tr><td><a href="/store/shop-a">Shop A</a><span>Bowenpally · Medium pieces</span></td><td><span>₹230</span><span>₹230 for <span>1 kg</span></span></td></tr>'
    + '<tr><td><a href="/store/shop-b">Shop B</a><span>Shaikpet · Large pieces</span></td><td><span>₹250</span><span>₹125 for <span>500 g</span></span></td></tr>'
    + '<tr><td><a href="/store/shop-c">Shop C</a><span>Puppalguda · Medium pieces</span></td><td><span>₹400</span><span>₹200 for <span>500 g</span></span></td></tr>'
    + '</tbody></table></details>'
    + '<details id="boneless"><summary><h3>Chicken boneless'
    + '<span>₹400 – ₹600 per kg · typical ₹500 · 3 shops</span></h3></summary>'
    + '<table><tbody>'
    + '<tr><td><a href="/store/shop-one">Shop One</a><span>Bowenpally · Boneless</span></td><td><span>₹400</span><span>₹400 for <span>1 kg</span></span></td></tr>'
    + '<tr><td><a href="/store/shop-two">Shop Two</a><span>Shaikpet · Boneless</span></td><td><span>₹500</span><span>₹250 for <span>500 g</span></span></td></tr>'
    + '<tr><td><a href="/store/shop-three">Shop Three</a><span>Puppalguda · Boneless</span></td><td><span>₹600</span><span>₹300 for <span>500 g</span></span></td></tr>'
    + '</tbody></table></details>';
  const items = parseHoodCard(chickenPage, html, { now });
  assert.equal(items.length, 2);
  assert.equal(items[0].commodity, "Chicken curry cut (skinless)");
  assert.equal(items[0].typical, 300);
  assert.equal(items[0].shops[1].price, 250);
  assert.equal(items[0].shops[1].packPrice, 125);
  assert.equal(items[0].shops[1].packDescription, "500 g");
  assert.equal(items[1].commodity, "Chicken boneless");
});

test("rejects missing, future and stale source dates instead of serving undated shop prices", () => {
  assert.deepEqual(parseHoodCard(eggsPage, '<details></details>', { now }), []);
  assert.deepEqual(parseHoodCard(eggsPage, validEggPage.replaceAll("2026-12-10", "2026-12-14"), { now }), []);
  assert.deepEqual(parseHoodCard(eggsPage, validEggPage.replaceAll("2026-12-10", "2026-12-07"), { now }), []);
});
