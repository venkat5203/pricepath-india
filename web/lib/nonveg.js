const POULTRY_HOME = "https://eggandchickenrates.in/";
const POULTRY_METHOD = "https://eggandchickenrates.in/how-we-collect-rates/";
const NFDB_DASHBOARD = "https://fmpisnfdb.in/prices/dashboard";
const NFDB_TELANGANA_MARKETS = "https://fmpisnfdb.in/markets/listing/25";
const HOOD_MUTTON = "https://thehoodapp.in/price/mutton";
const HOOD_CHICKEN = "https://thehoodapp.in/price/chicken";

let cachedAt = 0;
let cachedData = null;
let pending = null;

function cleanText(value) {
  return String(value || "")
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;|&#160;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/\s+/g, " ")
    .trim();
}

function extractClassBlock(html, className) {
  const pattern = new RegExp(
    '<([a-z0-9]+)[^>]*class=["' + "'" + '][^"' + "'" + ']*\\b' + className
      + '\\b[^"' + "'" + ']*["' + "'" + '][^>]*>([\\s\\S]*?)<\\/\\1>',
    "i",
  );
  return (html.match(pattern) || [])[2] || "";
}

function parseMoney(html) {
  const match = String(html || "").match(/₹\s*([\d,]+(?:\.\d{1,2})?)/);
  return match ? Number(match[1].replace(/,/g, "")) : null;
}

function parseChange(html, kind) {
  const block = extractClassBlock(html, "rc-chg");
  const text = cleanText(block);
  const directionClass = ((block.match(/class=["'][^"']*\b(up|down|flat)\b/i) || [])[1] || "flat").toLowerCase();
  const raw = parseMoney(block);
  let signed = raw == null ? 0 : raw;
  if (directionClass === "down") signed *= -1;
  if (kind === "egg" && raw != null) signed /= 100;
  return {
    direction: directionClass,
    amount: signed,
    label: text || "Previous-rate comparison not supplied",
  };
}

function parseCard(type, slug, html, reportDate) {
  const cityLabel = cleanText(extractClassBlock(html, "rc-city"));
  const city = cityLabel
    .replace(/\s+(?:egg|broiler|cull bird) rate today$/i, "")
    .trim();
  const priceBlock = extractClassBlock(html, "rc-price");
  const sourceValue = parseMoney(priceBlock);
  if (!city || sourceValue == null) return null;

  const unit = cleanText((priceBlock.match(/<small[^>]*>([\s\S]*?)<\/small>/i) || [])[1] || "");
  const change = parseChange(html, type);
  const href = ((html.match(/class=["']rc-more["'][^>]*href=["']([^"']+)/i) || [])[1] || "").trim();
  const unitParts = {};
  if (type === "egg") {
    const eggPrice = parseMoney((html.match(/<div>\s*1 egg\s*<b>([\s\S]*?)<\/b>\s*<\/div>/i) || [])[1]);
    const trayPrice = parseMoney((html.match(/<div>\s*Tray\s*\(30\)\s*<b>([\s\S]*?)<\/b>\s*<\/div>/i) || [])[1]);
    unitParts.perEgg = eggPrice == null ? sourceValue / 100 : eggPrice;
    unitParts.perTray = trayPrice;
  }

  const commodity = type === "egg"
    ? "Eggs"
    : type === "broiler"
      ? "Broiler chicken (live bird)"
      : "Cull bird (live bird)";

  return {
    id: type + "-" + slug,
    type,
    commodity,
    city,
    geography: city + ", India",
    price: type === "egg" ? Number(unitParts.perEgg.toFixed(2)) : sourceValue,
    rawPrice: sourceValue,
    rawUnit: unit || (type === "egg" ? "per 100 eggs" : "per kg"),
    displayUnit: type === "egg" ? "egg" : "kg live weight",
    trayPrice: unitParts.perTray ?? null,
    change: {
      ...change,
      amount: Number(change.amount.toFixed(2)),
    },
    reportDate,
    source: "Egg & Chicken Rates",
    sourceUrl: POULTRY_HOME,
    methodologyUrl: POULTRY_METHOD,
    detailsUrl: href ? new URL(href, POULTRY_HOME).toString() : POULTRY_HOME,
    rateMeaning: type === "egg"
      ? "NECC-zone suggested wholesale reference, not a shop price."
      : "Live-bird trade rate, not the price of dressed chicken or meat at a shop.",
    isRetailPrice: false,
  };
}

async function fetchPoultry() {
  const response = await fetch(POULTRY_HOME, {
    headers: {
      "user-agent": "Mozilla/5.0 (compatible; PRICEPATHIndia/1.0)",
      accept: "text/html",
    },
    signal: AbortSignal.timeout(12000),
  });
  if (!response.ok) throw new Error("Poultry rate source returned " + response.status);
  const html = await response.text();
  const dateModified = html.match(/"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})"/i);
  const reportDate = dateModified ? dateModified[1] : null;
  const updatedMatch = html.match(/Updated\s+today\s+at\s+([^<.]+(?:am|pm))/i);
  const updatedTime = updatedMatch ? cleanText(updatedMatch[1]) : "";
  const eggs = [];
  const broilers = [];
  const cullBirds = [];
  const pattern = /<template\s+id=["']card-(egg|broiler|cullbird)-([a-z0-9-]+)["'][^>]*>([\s\S]*?)<\/template>/gi;
  for (const match of html.matchAll(pattern)) {
    const type = match[1].toLowerCase();
    const item = parseCard(type, match[2].toLowerCase(), match[3], reportDate);
    if (!item) continue;
    if (type === "egg") eggs.push(item);
    else if (type === "broiler") broilers.push(item);
    else cullBirds.push(item);
  }
  if (!eggs.length && !broilers.length) {
    throw new Error("The poultry source did not return parseable dated market cards.");
  }
  return { reportDate, updatedTime, eggs, broilers, cullBirds };
}

const HOOD_PAGES = [
  {
    id: "hood-eggs",
    product: "White eggs (farm)",
    itemType: "eggs",
    url: "https://thehoodapp.in/price/eggs",
    unit: "dozen",
    meaning: "Retail selling prices across live local shops. Per-dozen rate; delivery is not included.",
  },
  {
    id: "hood-chicken",
    product: "Chicken curry cut (skinless)",
    itemType: "chicken",
    url: HOOD_CHICKEN,
    unit: "kg",
    meaning: "Retail selling prices for dressed chicken curry cut across live local shops. Delivery is not included.",
  },
  {
    id: "hood-mutton",
    product: "Mutton curry cut",
    itemType: "mutton",
    url: HOOD_MUTTON,
    unit: "kg",
    meaning: "Retail selling prices for mutton curry cut across live local shops. Delivery is not included.",
  },
];

function getAttribute(tag, name) {
  const match = tag.match(new RegExp(name + '\\s*=\\s*["' + "'" + ']([^"' + "'" + ']*)["' + "'" + ']', "i"));
  return match ? match[1] : "";
}

function getMetaDescription(html) {
  for (const match of html.matchAll(/<meta\b[^>]*>/gi)) {
    const tag = match[0];
    if (getAttribute(tag, "name").toLowerCase() === "description") {
      return cleanText(getAttribute(tag, "content"));
    }
  }
  return "";
}

function parseHoodCard(config, html) {
  const plain = cleanText(
    html
      .replace(/<script[\s\S]*?<\/script>/gi, " ")
      .replace(/<style[\s\S]*?<\/style>/gi, " "),
  );
  const summary = plain.match(
    /Lowest\s+₹?\s*([\d,]+)\s+Typical\s+₹?\s*([\d,]+)\s+Highest\s+₹?\s*([\d,]+)\s+Per\s+(kg|dozen)/i,
  );
  if (!summary) return null;

  const updated = plain.match(
    /Updated\s+(\d{1,2}\s+\w+\s+\d{4}),\s*(\d{1,2}:\d{2}\s*(?:am|pm))/i,
  );
  const description = getMetaDescription(html);
  const shopCount = description.match(/(\d+)\s+local shops/i) || plain.match(/(\d+)\s+shops?\s+on\s+Hood/i);
  const dateValue = updated ? updated[1] : "";
  const reportDate = dateValue
    ? new Date(dateValue + " 12:00:00 GMT+0530").toISOString().slice(0, 10)
    : null;
  const toNumber = (value) => Number(String(value).replace(/,/g, ""));
  const lowest = toNumber(summary[1]);
  const typical = toNumber(summary[2]);
  const highest = toNumber(summary[3]);
  if (![lowest, typical, highest].every(Number.isFinite)) return null;
  if (lowest > typical || typical > highest || lowest <= 0) return null;

  return {
    id: config.id,
    commodity: config.product,
    geography: "Hyderabad, India",
    city: "Hyderabad",
    category: config.itemType,
    source: "Hood",
    sourceUrl: config.url,
    reportDate,
    updatedTime: updated ? updated[2] : "",
    shopCount: shopCount ? Number(shopCount[1]) : null,
    lowest,
    typical,
    highest,
    unit: config.unit,
    displayUnit: config.unit === "dozen" ? "dozen" : "kg",
    rateMeaning: config.meaning,
    sourceDescription: description,
    isRetailPrice: true,
  };
}

async function fetchHoodRates() {
  const results = await Promise.all(HOOD_PAGES.map(async (page) => {
    try {
      const response = await fetch(page.url, {
        headers: {
          "user-agent": "Mozilla/5.0 (compatible; PRICEPATHIndia/1.0)",
          accept: "text/html",
        },
        signal: AbortSignal.timeout(8000),
      });
      if (!response.ok) throw new Error("Hood returned " + response.status);
      const html = await response.text();
      return parseHoodCard(page, html);
    } catch (_error) {
      return null;
    }
  }));
  return results.filter(Boolean);
}

async function load() {
  const [poultryResult, localShopRates] = await Promise.all([
    fetchPoultry().then((value) => ({ value, error: null })).catch((error) => ({ value: null, error })),
    fetchHoodRates(),
  ]);
  const poultry = poultryResult.value;
  if (!poultry && !localShopRates.length) {
    throw poultryResult.error || new Error("The poultry and local shop price publishers are temporarily unavailable.");
  }
  return {
    status: "ok",
    provider: poultry ? {
      name: "Egg & Chicken Rates",
      url: POULTRY_HOME,
      methodUrl: POULTRY_METHOD,
      disclaimerUrl: "https://eggandchickenrates.in/disclaimer/",
      reportDate: poultry.reportDate,
      updatedTime: poultry.updatedTime,
      updateDescription: "Rates are collected and checked by the publisher and copied to its website throughout the day.",
    } : null,
    poultryStatus: poultry ? "ok" : "unavailable",
    eggs: poultry?.eggs || [],
    broilers: poultry?.broilers || [],
    cullBirds: poultry?.cullBirds || [],
    localShopRates,
    localShopStatus: localShopRates.length === HOOD_PAGES.length ? "ok" : "partial",
    fish: {
      available: true,
      source: "National Fisheries Development Board · Fish Market Price Information System",
      url: NFDB_DASHBOARD,
      telanganaMarketList: NFDB_TELANGANA_MARKETS,
      marketSummary: "Telangana has 8 retail and 5 wholesale markets listed. Market, species, size and report date must be selected in the official portal.",
      limitation: "Fish rates are market- and size-specific. PRICEPATH does not turn a market quote into a city-wide shop price.",
    },
    localShopPrices: {
      city: "Hyderabad",
      source: "Hood",
      url: "https://thehoodapp.in/price",
      chickenUrl: HOOD_CHICKEN,
      muttonUrl: HOOD_MUTTON,
      eggsUrl: "https://thehoodapp.in/price/eggs",
      description: "Retailer-listed local selling prices across shops. These are shop prices, not wholesale market rates.",
    },
    retrievedAt: new Date().toISOString(),
  };
}

export async function getNonvegData() {
  const now = Date.now();
  if (cachedData && now - cachedAt < 5 * 60 * 1000) return cachedData;
  if (!pending) {
    pending = load()
      .then((data) => {
        cachedData = data;
        cachedAt = Date.now();
        return data;
      })
      .finally(() => {
        pending = null;
      });
  }
  return pending;
}
