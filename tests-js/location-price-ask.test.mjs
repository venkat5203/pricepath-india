import { mock } from "node:test";
import fixture from "./fixtures/market-snapshot.json" with { type: "json" };
mock.module(new URL("../web/data/market_prices_latest.json", import.meta.url).href, { defaultExport: fixture });
mock.timers.enable({ apis: ["Date"], now: new Date("2026-12-10T12:00:00+05:30") });
import test from "node:test";
import assert from "node:assert/strict";

const { default: handler } = await import("../web/api/ask.js");
const { getFoodMarketRecords } = await import("../web/lib/market-prices.js");

const OGD_RESOURCE = "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi";

function mockResponse() {
  return {
    statusCode: 200,
    headers: {},
    body: null,
    setHeader(name, value) { this.headers[name] = value; },
    status(code) { this.statusCode = code; return this; },
    json(value) { this.body = value; return this; },
  };
}

async function askAtLocation({ state, district, question, ip }) {
  const previousFetch = globalThis.fetch;
  let bridgePayload = null;
  let bridgeHeaders = null;
  process.env.PRICEPATH_API_BASE_URL = "https://pricepath-test-backend.example";
  process.env.AI_EXPLAIN_BRIDGE_TOKEN = "test-bridge-token";
  const hoodPage = '<!doctype html>'
    + '<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Dataset","temporalCoverage":"2026-12-10","dateModified":"2026-12-10T09:45:19.610Z"}]}</script>'
    + '<table><caption>Lowest, typical and highest price per kg for each item today</caption>'
    + '<tr><a href="#tomato">Tomato (tamata)</a><span>4 shops</span><td>₹35</td><td>₹42</td><td>₹50</td></tr></table>';
  globalThis.fetch = async (url, options = {}) => {
    if (String(url).includes("thehoodapp.in/price/vegetables")) {
      return new Response(hoodPage, { status: 200, headers: { "content-type": "text/html" } });
    }
    assert.equal(String(url), "https://pricepath-test-backend.example/analytics/explain-external");
    bridgePayload = JSON.parse(options.body);
    bridgeHeaders = options.headers;
    return new Response(JSON.stringify({
      mode: "gemini",
      ai_available: true,
      model: "gemini-test",
      explanation: "Verified location-specific market report answer.",
      evidence: {
        geography: bridgePayload.geography,
        latest_price: bridgePayload.latest_price,
        latest_date: bridgePayload.report_date,
      },
    }), { status: 200, headers: { "content-type": "application/json" } });
  };

  const response = mockResponse();
  try {
    await handler({
      method: "POST",
      headers: { "x-forwarded-for": ip },
      body: {
        item: null,
        location: { state, district },
        question,
      },
    }, response);
  } finally {
    globalThis.fetch = previousFetch;
  }
  return { response, bridgePayload, bridgeHeaders };
}

test("direct AI price question resolves Bengaluru Onion from Karnataka only", async () => {
  const { response, bridgePayload, bridgeHeaders } = await askAtLocation({
    state: "Karnataka",
    district: "Bengaluru",
    question: "What is today's onion price?",
    ip: "192.0.2.101",
  });
  assert.equal(response.statusCode, 200);
  assert.equal(response.body.mode, "gemini");
  assert.equal(response.body.aiAvailable, true);
  assert.equal(bridgePayload.source_kind, "agmarknet-market");
  assert.equal(bridgePayload.commodity, "Onion");
  assert.equal(bridgePayload.base_unit, "kg");
  assert.equal(bridgePayload.report_date, "2026-12-10");
  assert.match(bridgePayload.geography, /Bengaluru, Karnataka/);
  assert.ok(bridgePayload.latest_price > 0);
  assert.ok(bridgePayload.context.length <= 420);
  assert.match(bridgePayload.context, /Bengaluru APMC/);
  assert.match(bridgePayload.context, /AGMARKNET prices are published/);
  assert.match(bridgePayload.context, /not a retail-shop price/);
  assert.equal(bridgeHeaders["X-Pricepath-AI-Bridge-Token"], "test-bridge-token");
});

test("direct AI price question prefers Hyderabad retail shop report when fresh", async () => {
  const { response, bridgePayload } = await askAtLocation({
    state: "Telangana",
    district: "Hyderabad",
    question: "What is the tomato price today?",
    ip: "192.0.2.102",
  });
  assert.equal(response.statusCode, 200);
  assert.equal(response.body.mode, "gemini");
  assert.equal(bridgePayload.source_kind, "hood-vegetable");
  assert.equal(bridgePayload.commodity, "Tomato");
  assert.match(bridgePayload.geography, /Hyderabad, Telangana/);
  assert.equal(bridgePayload.latest_price, 42);
  assert.equal(bridgePayload.price_range_low, 35);
  assert.equal(bridgePayload.price_range_high, 50);
  assert.equal(bridgePayload.shop_count, 4);
  assert.equal(bridgePayload.report_date, "2026-12-10");
});

test("direct AI never borrows Bengaluru South prices for Bengaluru", async () => {
  const previousFetch = globalThis.fetch;
  let bridgeCalled = false;
  process.env.PRICEPATH_API_BASE_URL = "https://pricepath-test-backend.example";
  process.env.AI_EXPLAIN_BRIDGE_TOKEN = "test-bridge-token";
  globalThis.fetch = async () => {
    bridgeCalled = true;
    return new Response("{}", { status: 200 });
  };
  const response = mockResponse();
  try {
    await handler({
      method: "POST",
      headers: { "x-forwarded-for": "192.0.2.103" },
      body: {
        item: null,
        location: { state: "Karnataka", district: "Bengaluru" },
        question: "What is the beans price today?",
      },
    }, response);
  } finally {
    globalThis.fetch = previousFetch;
  }
  assert.equal(response.statusCode, 200);
  assert.equal(response.body.mode, "no_local_report");
  assert.match(response.body.answer, /will not substitute another city/i);
  assert.equal(bridgeCalled, false);
});

test("direct AI recognises an India-wide commodity but reports no local quote when absent", async () => {
  const previousFetch = globalThis.fetch;
  let bridgeCalled = false;
  globalThis.fetch = async () => {
    bridgeCalled = true;
    return new Response("{}", { status: 200 });
  };
  const response = mockResponse();
  try {
    await handler({
      method: "POST",
      headers: { "x-forwarded-for": "192.0.2.104" },
      body: {
        item: null,
        location: { state: "Karnataka", district: "Bengaluru" },
        question: "What is the tomato price today?",
      },
    }, response);
  } finally {
    globalThis.fetch = previousFetch;
  }
  assert.equal(response.statusCode, 200);
  assert.equal(response.body.mode, "no_local_report");
  assert.match(response.body.answer, /Tomato market report/);
  assert.equal(bridgeCalled, false);
});

test("AI explanation for a grouped market card uses its same-day local market reports", async () => {
  const allRows = getFoodMarketRecords().items;
  const tomatoRows = allRows.filter((row) =>
    row.state === "Telangana"
    && row.district === "Hyderabad"
    && String(row.displayName || row.commodity).toLowerCase() === "tomato"
  );
  assert.ok(tomatoRows.length > 1, "snapshot contains multiple Hyderabad tomato market reports");
  const latestDate = tomatoRows.reduce((latest, row) => row.reportDate > latest ? row.reportDate : latest, "");
  const rows = tomatoRows.filter((row) => row.reportDate === latestDate);
  const representative = rows[0];
  const previousFetch = globalThis.fetch;
  const previousApiBase = process.env.PRICEPATH_API_BASE_URL;
  const previousBridgeToken = process.env.AI_EXPLAIN_BRIDGE_TOKEN;
  let bridgePayload = null;
  process.env.PRICEPATH_API_BASE_URL = "https://pricepath-test-backend.example";
  process.env.AI_EXPLAIN_BRIDGE_TOKEN = "test-bridge-token";
  globalThis.fetch = async (url, options = {}) => {
    assert.equal(String(url), "https://pricepath-test-backend.example/analytics/explain-external");
    bridgePayload = JSON.parse(options.body);
    return new Response(JSON.stringify({
      mode: "gemini",
      ai_available: true,
      model: "gemini-test",
      explanation: "Combined local market reports checked.",
    }), { status: 200, headers: { "content-type": "application/json" } });
  };

  const response = mockResponse();
  try {
    await handler({
      method: "POST",
      headers: { "x-forwarded-for": "192.0.2.110" },
      body: {
        item: {
          ...representative,
          sourceKind: "agmarknet-market",
          marketReportIds: rows.map((row) => row.id),
        },
        question: "Explain today's tomato market price.",
      },
    }, response);
  } finally {
    globalThis.fetch = previousFetch;
    if (previousApiBase === undefined) delete process.env.PRICEPATH_API_BASE_URL;
    else process.env.PRICEPATH_API_BASE_URL = previousApiBase;
    if (previousBridgeToken === undefined) delete process.env.AI_EXPLAIN_BRIDGE_TOKEN;
    else process.env.AI_EXPLAIN_BRIDGE_TOKEN = previousBridgeToken;
  }

  const marketMedians = [...new Map(rows.reduce((map, row) => {
    if (!map.has(row.market)) map.set(row.market, []);
    map.get(row.market).push(Number(row.modalPricePerKg));
    return map;
  }, new Map())).values()].map((values) => {
    const sorted = values.sort((a, b) => a - b);
    const middle = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[middle] : Number(((sorted[middle - 1] + sorted[middle]) / 2).toFixed(2));
  }).sort((a, b) => a - b);
  const middle = Math.floor(marketMedians.length / 2);
  const expectedMedian = marketMedians.length % 2
    ? marketMedians[middle]
    : Number(((marketMedians[middle - 1] + marketMedians[middle]) / 2).toFixed(2));

  assert.equal(response.statusCode, 200);
  assert.equal(response.body.mode, "gemini");
  assert.equal(bridgePayload.source_kind, "agmarknet-market");
  assert.equal(bridgePayload.latest_price, expectedMedian);
  assert.equal(bridgePayload.price_range_low, Math.min(...rows.map((row) => Number(row.minPricePerKg))));
  assert.equal(bridgePayload.price_range_high, Math.max(...rows.map((row) => Number(row.maxPricePerKg))));
  assert.match(bridgePayload.context, /Across 3 markets/);
  assert.match(bridgePayload.context, /RYTHU BAZAR/i);
  assert.match(bridgePayload.context, /not a retail-shop price/);
});
