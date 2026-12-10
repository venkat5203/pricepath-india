const OGD_RESOURCE =
  "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi";
const OGD_API =
  "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070";
const OGD_API_KEY = "579b464db66ec23bdd000001cdc3b564546246a772a26393094f5645";
const REPORT_MAX_AGE_DAYS = 3;
const CACHE_MS = 15 * 60 * 1000;
const STALE_CACHE_MS = 6 * 60 * 60 * 1000;

const VEGETABLE_PATTERNS = [
  /\btomato\b/i, /\bonion\b/i, /\bpotato\b/i, /\bbrinjal\b/i,
  /\bbhindi\b/i, /ladies.?finger/i, /\bokra\b/i, /green.?chilli/i,
  /\bcarrot\b/i, /\bcabbage\b/i, /\bcauliflower\b/i, /beans?/i,
  /cucum(b|b)ar|cucumber/i, /\bbeetroot\b/i, /\bginger\b/i, /\bgarlic\b/i,
  /ridge.?gourd|ridgeguard/i, /bitter.?gourd/i, /bottle.?gourd/i, /snake.?gourd/i,
  /leafy.?vegetable/i, /field.?bean/i, /little.?gourd/i, /cluster.?bean/i,
  /elephant.?yam/i, /colacasia|colocasia|taro/i, /banana.?green/i,
  /wild.?cucumber/i, /\bpumpkin\b/i, /\bdrumstick\b/i, /\bpeas\b/i,
  /sweet.?potato/i, /\bradish\b/i, /\bturnip\b/i, /\bspinach\b/i,
  /\bcoriander\b/i, /\bmint\b/i, /\bfenugreek\b/i, /\bcelery\b/i,
];

let cacheValue = null;
let cacheAt = 0;
let pending = null;

export function parseArrivalDate(value) {
  const match = String(value || "").trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!match) return null;
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day
  ) return null;
  return String(year) + "-" + String(month).padStart(2, "0") + "-" + String(day).padStart(2, "0");
}

function daysBetween(dateText, now) {
  const date = new Date(String(dateText) + "T00:00:00Z");
  if (!Number.isFinite(date.getTime())) return Infinity;
  return Math.max(0, Math.floor((now.getTime() - date.getTime()) / 86400000));
}

function cleanNumber(value) {
  const n = Number(String(value ?? "").replace(/,/g, "").trim());
  return Number.isFinite(n) && n > 0 ? n : null;
}

function slugify(value) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function normaliseCommodity(value) {
  const original = String(value || "").replace(/\s+/g, " ").trim();
  const text = original.toLowerCase();
  const aliases = [
    [/^cucum(b|b)ar|^wild cucumber/i, "Cucumber"],
    [/^ridgeguard|^ridge gourd/i, "Ridge gourd"],
    [/^ladies.?finger|^bhindi|^okra/i, "Lady finger"],
    [/^french beans/i, "French beans"],
    [/^field bean/i, "Flat beans"],
    [/^little gourd/i, "Ivy gourd"],
    [/^green chilli/i, "Green chilli"],
    [/^banana\s*-\s*green/i, "Raw banana"],
    [/^leafy vegetable/i, "Leafy vegetables"],
    [/^colacasia|^colocasia/i, "Colocasia"],
    [/^elephant yam/i, "Elephant yam"],
    [/^cluster beans/i, "Cluster beans"],
  ];
  for (const entry of aliases) if (entry[0].test(text)) return entry[1];
  return original.replace(/\s*\([^)]*\)\s*/g, " ").replace(/\s+/g, " ").trim();
}

function isVegetable(value) {
  const name = String(value || "");
  return VEGETABLE_PATTERNS.some((pattern) => pattern.test(name));
}

function isRythuBazaar(value) {
  return /\bRBZ\b|rythu[\s-]*bazar/i.test(String(value || ""));
}

function localDistrict(value) {
  return /^(hyderabad|ranga\s*reddy|rangareddy)$/i.test(String(value || "").trim());
}

function marketLabel(value) {
  return String(value || "")
    .replace(/\s*,?\s*RBZ\s*/i, "")
    .replace(/\s+/g, " ")
    .trim() + " Rythu Bazaar";
}

export function normalizeMarketRecords(records, options = {}) {
  const now = options.now instanceof Date ? options.now : new Date();
  const maxAgeDays = Number.isFinite(options.maxAgeDays) ? options.maxAgeDays : REPORT_MAX_AGE_DAYS;
  const output = [];
  const seen = new Set();

  for (const row of Array.isArray(records) ? records : []) {
    const district = String(row?.district || "").trim();
    const market = String(row?.market || "").trim();
    const commodity = String(row?.commodity || "").trim();
    const reportDate = parseArrivalDate(row?.arrival_date);
    if (!reportDate || daysBetween(reportDate, now) > maxAgeDays) continue;
    if (!localDistrict(district) || !isRythuBazaar(market) || !isVegetable(commodity)) continue;

    const rawMin = cleanNumber(row.min_price);
    const rawMax = cleanNumber(row.max_price);
    const rawModal = cleanNumber(row.modal_price);
    if (rawMin == null || rawMax == null || rawModal == null) continue;
    if (rawMin > rawModal || rawModal > rawMax) continue;

    const marketName = marketLabel(market);
    const displayName = normaliseCommodity(commodity);
    const variety = String(row.variety || "").trim();
    const grade = String(row.grade || "").trim();
    const key = [reportDate, market, commodity, variety, grade].join("|").toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);

    output.push({
      id: "ogd-rbz-" + slugify(market) + "-" + slugify(commodity) + "-" + slugify(variety) + "-" + reportDate,
      slug: slugify(displayName),
      commodity,
      displayName,
      variety,
      grade,
      market: marketName,
      marketCode: market,
      district,
      geography: marketName + ", " + district + ", Telangana, India",
      region: "Hyderabad area",
      source: "AGMARKNET via Government Open Data Platform",
      sourceUrl: OGD_RESOURCE,
      reportDate,
      originalUnit: "quintal",
      originalMinPrice: rawMin,
      originalMaxPrice: rawMax,
      originalModalPrice: rawModal,
      minPricePerKg: Number((rawMin / 100).toFixed(2)),
      maxPricePerKg: Number((rawMax / 100).toFixed(2)),
      modalPricePerKg: Number((rawModal / 100).toFixed(2)),
      unit: "kg",
      displayUnit: "kg",
      priceType: "rythu_bazaar_market_report",
      marketLevel: "rythu_bazaar_report",
      priceLayer: "rythu_bazaar_market_report",
      sourceKind: "agmarknet-rbz",
      rateMeaning:
        "Government market-reported modal rate for this Rythu Bazaar. The source reports rupees per quintal; PRICEPATH divides by 100 to show rupees per kg. This is a market reference, not a guaranteed price at every individual stall.",
    });
  }

  return output.sort((a, b) =>
    a.displayName.localeCompare(b.displayName, "en-IN") ||
    a.market.localeCompare(b.market, "en-IN") ||
    a.reportDate.localeCompare(b.reportDate),
  );
}

function updatedAtLabel(value) {
  if (!value || !Number.isFinite(Date.parse(value))) return "";
  return new Date(value).toLocaleTimeString("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "numeric",
    minute: "2-digit",
  }) + " IST";
}

async function fetchLatest(options = {}) {
  const apiBase = String(process.env.PRICEPATH_API_BASE_URL || "").replace(/\/+$/, "");
  const bridgeToken = String(process.env.AI_EXPLAIN_BRIDGE_TOKEN || "");
  const useRenderRelay = Boolean(apiBase && bridgeToken);
  const query = new URLSearchParams({
    "api-key": OGD_API_KEY,
    format: "json",
    limit: "500",
    "filters[state.keyword]": "Telangana",
  });
  const url = useRenderRelay
    ? apiBase + "/market-prices/rythu-bazaar" + (options.forceRefresh ? "?refresh=true" : "")
    : OGD_API + "?" + query.toString();
  const headers = useRenderRelay
    ? { "X-Pricepath-AI-Bridge-Token": bridgeToken, accept: "application/json" }
    : {
        "user-agent": "Mozilla/5.0 (compatible; PRICEPATHIndia/1.0; public government-data client)",
        accept: "application/json",
      };
  const response = await fetch(url, {
    headers,
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) throw new Error("Government market-data feed returned " + response.status);
  const payload = await response.json();
  if (!Array.isArray(payload.records)) {
    throw new Error("Government market-data feed returned an unexpected response.");
  }

  const now = new Date();
  const items = normalizeMarketRecords(payload.records, { now });
  const newestDate = items.reduce((latest, item) =>
    item.reportDate > latest ? item.reportDate : latest, "");
  const updatedAt = String(payload.updated_date || "");
  const metadataAge = updatedAt && Number.isFinite(Date.parse(updatedAt))
    ? Math.max(0, (now.getTime() - Date.parse(updatedAt)) / 86400000)
    : null;

  return {
    status: payload.status === "stale" ? "stale" : items.length ? "ok" : "no_recent_reports",
    isAvailable: items.length > 0,
    geography: "Hyderabad area, Telangana, India",
    reportDate: newestDate || null,
    updatedAt: Number.isFinite(Date.parse(updatedAt)) ? updatedAt : null,
    updatedTime: updatedAtLabel(updatedAt),
    metadataAgeDays: metadataAge == null ? null : Number(metadataAge.toFixed(2)),
    marketCount: new Set(items.map((item) => item.market)).size,
    items,
    staleReason: payload.stale_reason || null,
    source: {
      name: "AGMARKNET via Government Open Data Platform",
      publisher: "Ministry of Agriculture & Farmers Welfare, Government of India",
      url: OGD_RESOURCE,
      dataUrl: OGD_API,
      updateFrequency: "Daily, as reported by participating markets",
      conversion: "The source reports rupees per quintal. Values are divided by 100 for rupees per kg.",
    },
    rateMeaning:
      "These are dated market-committee reports for Rythu Bazaar markets in Hyderabad and Ranga Reddy districts. Modal price is the most commonly reported market rate; it is not a guaranteed seller-level retail price.",
    retrievedAt: now.toISOString(),
  };
}

export async function getVegetableMarketRates(options = {}) {
  const now = Date.now();
  if (!options.forceRefresh && cacheValue && now - cacheAt < CACHE_MS) return cacheValue;
  if (!pending) {
    pending = fetchLatest({ forceRefresh: Boolean(options.forceRefresh) })
      .then((data) => {
        cacheValue = data;
        cacheAt = Date.now();
        return data;
      })
      .catch((error) => {
        if (cacheValue && Date.now() - cacheAt < STALE_CACHE_MS) {
          return {
            ...cacheValue,
            status: "stale",
            staleReason: "The government publisher could not be refreshed; showing the last successfully retrieved report with its original date.",
          };
        }
        throw error;
      })
      .finally(() => {
        pending = null;
      });
  }
  return pending;
}
