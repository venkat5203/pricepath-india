import marketSnapshot from "../data/market_prices_latest.json" with { type: "json" };

const OGD_RESOURCE =
  "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi";
const OGD_API =
  "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070";
const REPORT_MAX_AGE_DAYS = 3;
const CACHE_MS = 15 * 60 * 1000;
const SNAPSHOT_STALE_HOURS = 18;

export const INDIA_STATES_AND_UTS = [
  "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
  "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
  "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
  "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
  "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
  "Andaman and Nicobar Islands", "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu", "Delhi",
  "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry",
];

const STATE_ALIASES = new Map([
  ["keralam", "Kerala"],
  ["chattisgarh", "Chhattisgarh"],
  ["orissa", "Odisha"],
  ["nct of delhi", "Delhi"],
  ["pondicherry", "Puducherry"],
  ["puduchery", "Puducherry"],
  ["andaman and nicobar", "Andaman and Nicobar Islands"],
  ["jammu & kashmir", "Jammu and Kashmir"],
  ["dadra and nagar haveli", "Dadra and Nagar Haveli and Daman and Diu"],
  ["daman and diu", "Dadra and Nagar Haveli and Daman and Diu"],
]);

const VEGETABLE_PATTERNS = [
  /\btomato\b/i, /\bonion\b/i, /\bpotato\b/i, /\bbrinjal\b/i,
  /\bbhindi\b/i, /ladies.?finger/i, /\bokra\b/i, /green.?chilli/i,
  /\bcarrot\b/i, /\bcabbage\b/i, /\bcauliflower\b/i, /\bbeans?\b/i,
  /french.?beans?/i, /cluster.?beans?/i, /cow.?pea/i, /field.?bean/i,
  /cucum(b|b)ar|cucumber/i, /\bbeetroot\b/i, /\bginger\b/i, /\bgarlic\b/i,
  /ridge.?gourd|ridgeguard|tori/i, /bitter.?gourd|karela/i,
  /bottle.?gourd|lauki/i, /snake.?gourd/i, /sponge.?gourd|luffa/i,
  /leafy.?vegetable/i, /\bspinach\b/i, /\bamaranthus\b/i, /\bmethi\b/i,
  /fenugreek.?leaves/i, /coriander.?leaves/i, /curry.?leaves/i,
  /\bdrumstick\b/i, /moringa/i, /elephant.?yam/i, /colacasia|colocasia|taro/i,
  /banana.?green|raw.?banana/i, /wild.?cucumber/i, /\bpumpkin\b/i,
  /\bpeas\b/i, /green.?peas/i, /sweet.?potato/i, /\bradish\b/i,
  /\bturnip\b/i, /\bcapsicum\b/i, /bell.?pepper/i, /green.?pepper/i,
  /\bmushroom/i, /\bcelery\b/i, /\bcorn\b/i, /baby.?corn/i,
  /\bparwal\b/i, /\bpointed.?gourd/i, /\bivy.?gourd|little.?gourd/i,
  /\bash.?gourd\b/i, /\bsuvarna.?gadde/i, /\bchow.?chow\b/i,
];


const FOOD_PATTERNS = [
  // Grains, cereals and their common market names.
  /\\brice\\b|\\bpaddy\\b|\\bwheat\\b|\\bmaize\\b|\\bcorn\\b|\\bbeaten rice\\b|\\bbroken rice\\b|\\bmaida\\b/i,
  /\\bmillet\\b|\\bjowar\\b|\\bbajra\\b|\\bcumbu\\b|\\bragi\\b|\\bbarley\\b|\\bkodo\\b|\\bquinoa\\b|\\bvaragu\\b/i,
  // Pulses and dals.
  /\\bgram\\b|\\bchana\\b|\\btur\\b|\\barhar\\b|\\burad\\b|\\bmoong\\b|\\bmasur\\b|\\blentil\\b/i,
  /\\bchickpea\\b|\\bpeas\\b|\\bpulses?\\b|\\bsoyabean\\b|\\bsoybean\\b|\\bkulthi\\b|\\bhorse gram\\b|\\bcowpea\\b|\\blobia\\b/i,
  /\\bavare\\b|\\bmataki\\b|\\bmoath\\b|\\bfield pea\\b|\\bteora\\b|\\bchholia\\b|\\bgreen gram\\b|\\bblack gram\\b/i,
  // Fruits and nuts.
  /\\bapple\\b|\\bbanana\\b|\\bmango\\b|\\borange\\b|\\bgrapes?\\b|\\bguava\\b|\\bamla\\b/i,
  /\\bpapaya\\b|\\bpomegranate\\b|\\bwatermelon\\b|\\bmelon\\b|\\blemon\\b|\\blime\\b|\\bsweet lime\\b|\\bmousambi\\b/i,
  /\\bsapota\\b|\\bchikoo\\b|\\bchikoos\\b|\\bpear\\b|\\bplum\\b|\\bkiwi\\b|\\bpineapple\\b|\\bjack fruit\\b|\\bjackfruit\\b/i,
  /\\bcustard apple\\b|\\bsharifa\\b|\\bber\\b|\\bzizyphus\\b|\\bkinnow\\b|\\bpersimmon\\b|\\bfig\\b|\\banjeer\\b/i,
  /\\bcashew\\b|\\bnut\\b|\\btender coconut\\b|\\bcoconut seed\\b|\\bcoconut\\b|\\barecanut\\b|\\bsupari\\b/i,
  // Vegetables, roots and greens not already included by the main vegetable patterns.
  /\\bamaranthus\\b|\\bchow chow\\b|\\bchappan kaddu\\b|\\btinda\\b|\\bparval\\b|\\bpointed gourd\\b/i,
  /\\bseemebadnekai\\b|\\bthondekai\\b|\\bthogrikai\\b|\\bsem\\b|\\bsurat beans\\b|\\bpapadi\\b/i,
  /\\bother green and fresh vegetables\\b|\\bgreen avare\\b|\\bpeas wet\\b|\\bpea pod\\b|\\bpea cod\\b/i,
  /\\btaro leaves\\b|\\btaro stem\\b|\\barvi\\b|\\btapioca\\b|\\bwater chestnut\\b|\\bsweet saag\\b/i,
  // Spices, edible oils, seeds and kitchen ingredients.
  /\\bmustard\\b|\\bgroundnut\\b|\\bsunflower\\b|\\bpalm oil\\b|\\bcoconut oil\\b|\\bsesame\\b|\\bgingelly\\b/i,
  /\\bginger\\b|\\bgarlic\\b|\\bturmeric\\b|\\bcumin\\b|\\bjeera\\b|\\bcoriander\\b|\\bpepper\\b|\\bchilli\\b/i,
  /\\bfenugreek\\b|\\bmethi\\b|\\bmentha\\b|\\bsoanf\\b|\\bcumin seed\\b|\\bcorriander seed\\b|\\bcastor seed\\b/i,
  /\\bgroundnut pods?\\b|\\bgroundnut split\\b|\\bcopra\\b|\\blinseed\\b|\\bsafflower\\b|\\bpoppy seeds?\\b/i,
  // Dairy, sweeteners, fish and other edible commodities in the same public feed.
  /\\bsugar\\b|\\bjaggery\\b|\\bgur\\b|\\brab\\b|\\bmolasses\\b|\\bhoney\\b/i,
  /\\bmilk\\b|\\bghee\\b|\\bbutter\\b|\\bcurd\\b|\\beggs?\\b|\\bchicken\\b|\\bcock\\b/i,
  /\\bfish\\b|\\bprawn\\b|\\bprawns\\b|\\bseafood\\b/i,
  /\\bcoffee\\b|\\bcocoa\\b|\\btea\\b|\\bmaize sweet corn\\b|\\bsweet corn\\b/i,
];

let cacheValue = null;
let cacheAt = 0;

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

export function canonicalState(value) {
  const original = String(value || "").replace(/\s+/g, " ").trim();
  const alias = STATE_ALIASES.get(original.toLowerCase());
  if (alias) return alias;
  const match = INDIA_STATES_AND_UTS.find((state) => state.toLowerCase() === original.toLowerCase());
  return match || original;
}

function normaliseCommodity(value) {
  const original = String(value || "").replace(/\s+/g, " ").trim();
  const text = original.toLowerCase();
  const aliases = [
    [/^cucum(b|b)ar|^wild cucumber/i, "Cucumber"],
    [/^ridgeguard|^ridge gourd|^tori/i, "Ridge gourd"],
    [/^karela|^bitter gourd/i, "Bitter gourd"],
    [/^lauki|^bottle gourd/i, "Bottle gourd"],
    [/^ladies.?finger|^bhindi|^okra/i, "Lady finger"],
    [/^french beans/i, "French beans"],
    [/^field bean/i, "Flat beans"],
    [/^little gourd|^ivy gourd/i, "Ivy gourd"],
    [/^green chilli/i, "Green chilli"],
    [/^banana\s*-\s*green|^raw banana/i, "Raw banana"],
    [/^leafy vegetable/i, "Leafy vegetables"],
    [/^colacasia|^colocasia/i, "Colocasia"],
    [/^elephant yam/i, "Elephant yam"],
    [/^cluster beans/i, "Cluster beans"],
    [/^drumstick/i, "Drumstick"],
    [/^capsicum|^bell pepper/i, "Capsicum"],
  ];
  for (const entry of aliases) if (entry[0].test(text)) return entry[1];
  return original.replace(/\s*\([^)]*\)\s*/g, " ").replace(/\s+/g, " ").trim();
}

function isVegetable(value) {
  const name = String(value || "");
  return VEGETABLE_PATTERNS.some((pattern) => pattern.test(name));
}

export function isFoodCommodity(value) {
  const name = String(value || "");
  return isVegetable(name) || FOOD_PATTERNS.some((pattern) => pattern.test(name));
}

function marketLabel(value) {
  const original = String(value || "").replace(/\s+/g, " ").trim();
  const withoutCode = original.replace(/\s*,?\s*RBZ\s*/i, "").trim();
  if (/rythu[\s-]*bazar/i.test(original) || /\bRBZ\b/i.test(original)) {
    return withoutCode + (/\brythu\b/i.test(withoutCode) ? "" : " Rythu Bazaar");
  }
  return withoutCode;
}

function marketType(value) {
  const name = String(value || "");
  if (/rythu[\s-]*bazar|\bRBZ\b/i.test(name)) return "Rythu Bazaar";
  if (/uzhavar.?sandhai|farmer.?market/i.test(name)) return "Farmers market";
  if (/apmc|regulated market|market yard/i.test(name)) return "APMC market";
  return "Reported market";
}

export function normalizeMarketRecords(records, options = {}) {
  const now = options.now instanceof Date ? options.now : new Date();
  const maxAgeDays = Number.isFinite(options.maxAgeDays) ? options.maxAgeDays : REPORT_MAX_AGE_DAYS;
  const stateFilter = options.state ? canonicalState(options.state).toLowerCase() : "";
  const districtFilter = String(options.district || "").trim().toLowerCase();
  const output = [];
  const seen = new Set();

  for (const row of Array.isArray(records) ? records : []) {
    const state = canonicalState(row?.state);
    const district = String(row?.district || "").trim();
    const market = String(row?.market || "").trim();
    const commodity = String(row?.commodity || "").trim();
    const reportDate = parseArrivalDate(row?.arrival_date);
    if (!state || !district || !market || !reportDate) continue;
    if (daysBetween(reportDate, now) > maxAgeDays) continue;
    if (stateFilter && state.toLowerCase() !== stateFilter) continue;
    if (districtFilter && district.toLowerCase() !== districtFilter) continue;
    if (options.onlyVegetables !== false && !isVegetable(commodity)) continue;

    const rawMin = cleanNumber(row.min_price);
    const rawMax = cleanNumber(row.max_price);
    const rawModal = cleanNumber(row.modal_price);
    if (rawMin == null || rawMax == null || rawModal == null) continue;
    if (rawMin > rawModal || rawModal > rawMax) continue;

    const marketName = marketLabel(market);
    const displayName = normaliseCommodity(commodity);
    const variety = String(row.variety || "").trim();
    const grade = String(row.grade || "").trim();
    const key = [state, district, market, commodity, variety, grade, reportDate].join("|").toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);

    const kind = marketType(market);
    output.push({
      id: "ogd-" + slugify(state) + "-" + slugify(district) + "-" + slugify(market)
        + "-" + slugify(commodity) + "-" + slugify(variety) + "-" + slugify(grade) + "-" + reportDate,
      slug: slugify(displayName),
      commodity,
      displayName,
      variety,
      grade,
      state,
      district,
      market: marketName,
      marketCode: market,
      marketType: kind,
      geography: marketName + ", " + district + ", " + state + ", India",
      region: state,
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
      priceType: "market_modal",
      marketLevel: kind,
      priceLayer: "reported_market_price",
      sourceKind: "agmarknet-market",
      rateMeaning:
        "Government-reported modal market rate at " + marketName + ", " + district + ", " + state
        + ". The source reports rupees per quintal; RATEORA divides by 100 to show rupees per kg. "
        + "This is a market reference, not a guaranteed retail shop price.",
    });
  }

  return output.sort((a, b) =>
    a.state.localeCompare(b.state, "en-IN") ||
    a.district.localeCompare(b.district, "en-IN") ||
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

function buildLocationCatalog(records) {
  const districts = new Map();
  for (const row of Array.isArray(records) ? records : []) {
    const state = canonicalState(row?.state);
    const district = String(row?.district || "").trim();
    if (!state || !district) continue;
    if (!districts.has(state)) districts.set(state, new Set());
    districts.get(state).add(district);
  }

  const districtsByState = {};
  for (const state of INDIA_STATES_AND_UTS) {
    districtsByState[state] = [...(districts.get(state) || [])]
      .sort((a, b) => a.localeCompare(b, "en-IN"));
  }
  for (const [state, names] of districts.entries()) {
    if (!districtsByState[state]) {
      districtsByState[state] = [...names].sort((a, b) => a.localeCompare(b, "en-IN"));
    }
  }
  return {
    states: [...INDIA_STATES_AND_UTS],
    districtsByState,
    sourceReportedStateCount: districts.size,
    sourceReportedDistrictCount: [...districts.values()].reduce((sum, set) => sum + set.size, 0),
  };
}

function parseReportDate(value) {
  const date = parseArrivalDate(value);
  return date || "";
}

function getSnapshotData() {
  const snapshot = marketSnapshot && typeof marketSnapshot === "object" ? marketSnapshot : {};
  const records = Array.isArray(snapshot.records) ? snapshot.records : [];
  if (!records.length) throw new Error("The published nationwide market snapshot is empty.");
  return { snapshot: snapshot.snapshot || {}, records };
}

let lastSnapshotMeta = null;

async function fetchLatest() {
  const { snapshot, records } = getSnapshotData();
  const now = new Date();
  const items = normalizeMarketRecords(records, { now });
  const newestDate = items.reduce((latest, item) =>
    item.reportDate > latest ? item.reportDate : latest, "");
  const sourceUpdatedAt = String(snapshot.source_updated_at || "");
  const fetchedAt = String(snapshot.fetched_at_utc || "");
  const fetchedMs = Date.parse(fetchedAt);
  const ageHours = Number.isFinite(fetchedMs)
    ? Math.max(0, (now.getTime() - fetchedMs) / 3600000)
    : Infinity;
  const locations = buildLocationCatalog(records);
  const output = {
    status: ageHours > SNAPSHOT_STALE_HOURS ? "stale" : items.length ? "ok" : "no_recent_reports",
    isAvailable: items.length > 0,
    geography: "India",
    reportDate: newestDate || null,
    updatedAt: Number.isFinite(Date.parse(sourceUpdatedAt)) ? sourceUpdatedAt : null,
    updatedTime: updatedAtLabel(sourceUpdatedAt),
    fetchedAt,
    snapshotAgeHours: Number.isFinite(ageHours) ? Number(ageHours.toFixed(1)) : null,
    sourceRecordCount: Number(snapshot.valid_record_count || records.length),
    marketCount: new Set(items.map((item) => [item.state, item.district, item.market].join("|"))).size,
    stateCount: locations.sourceReportedStateCount,
    districtCount: locations.sourceReportedDistrictCount,
    locations,
    items,
    source: {
      name: "AGMARKNET via Government Open Data Platform",
      publisher: "Directorate of Marketing & Inspection, Ministry of Agriculture & Farmers Welfare, Government of India",
      url: OGD_RESOURCE,
      dataUrl: OGD_API,
      updateFrequency: "Daily, as participating markets report",
      conversion: "The source reports rupees per quintal. Values are divided by 100 for rupees per kg.",
      priceType: "Market modal price. This is not a retailer-verified consumer price.",
    },
    rateMeaning:
      "These are dated, location-specific market reports from participating markets across India. "
      + "The modal rate is a market reference and is not a guaranteed price at every retail shop.",
    retrievedAt: now.toISOString(),
  };
  lastSnapshotMeta = { fetchedAt, ageHours: output.snapshotAgeHours };
  return output;
}

export async function getVegetableMarketRates(options = {}) {
  const now = Date.now();
  if (!options.forceRefresh && cacheValue && now - cacheAt < CACHE_MS) return cacheValue;
  const data = await fetchLatest();
  cacheValue = data;
  cacheAt = now;
  return data;
}

export function getFoodMarketRecords(options = {}) {
  const { snapshot, records } = getSnapshotData();
  const items = normalizeMarketRecords(records, {
    state: options.state,
    district: options.district,
    onlyVegetables: false,
    now: options.now instanceof Date ? options.now : new Date(),
  }).filter((item) => isFoodCommodity(item.commodity));
  return {
    items,
    fetchedAt: snapshot.fetched_at_utc || null,
    sourceUpdatedAt: snapshot.source_updated_at || null,
  };
}

export function getMarketSnapshotMeta() {
  return lastSnapshotMeta;
}
