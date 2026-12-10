const POULTRY_HOME = "https://eggandchickenrates.in/";
const POULTRY_METHOD = "https://eggandchickenrates.in/how-we-collect-rates/";
const NFDB_DASHBOARD = "https://fmpisnfdb.in/prices/dashboard";
const NFDB_TELANGANA_MARKETS = "https://fmpisnfdb.in/markets/listing/25";
const HOOD_MUTTON = "https://thehoodapp.in/price/mutton";
const HOOD_VEGETABLES = "https://thehoodapp.in/price/vegetables";
const HOOD_CHICKEN = "https://thehoodapp.in/price/chicken";

let cachedAt = 0;
let cachedData = null;
let pending = null;

function cleanText(value) {
  return String(value || "")
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;|&#160;/gi, " ")
    .replace(/&#8377;|&#x20b9;|&rupee;/gi, "₹")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#x27;|&#39;|&apos;/gi, "'")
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
  const text = cleanText(html).replace(/,/g, " ");
  const match = text.match(/(?:₹|Rs\.?|INR)?\s*([0-9]+(?:\.[0-9]{1,2})?)/i);
  return match ? Number(match[1]) : null;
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
    meaning: "Retail selling prices for white farm eggs across participating Hyderabad shops. Rates are normalized per dozen; delivery is not included.",
  },
  {
    id: "hood-chicken",
    product: "Chicken curry cut (skinless)",
    itemType: "chicken",
    url: HOOD_CHICKEN,
    unit: "kg",
    meaning: "Retail selling prices for the listed chicken cut across participating Hyderabad shops. Rates are normalized per kg; delivery is not included.",
  },
  {
    id: "hood-mutton",
    product: "Mutton curry cut",
    itemType: "mutton",
    url: HOOD_MUTTON,
    unit: "kg",
    meaning: "Retail selling prices for the listed mutton cut across participating Hyderabad shops. Rates are normalized per kg; delivery is not included.",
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

export function parseHoodCard(config, html, options = {}) {
  let dataset = null;
  for (const jsonLd of html.matchAll(
    /<script\b[^>]*type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi,
  )) {
    try {
      const structured = JSON.parse(jsonLd[1]);
      const graph = Array.isArray(structured["@graph"]) ? structured["@graph"] : [structured];
      dataset = graph.find((item) =>
        String(item["@type"] || "").toLowerCase() === "dataset",
      ) || dataset;
      if (dataset) break;
    } catch (_error) {
      continue;
    }
  }
  if (!dataset) return [];

  const reportDate = String(dataset.temporalCoverage || dataset.dateModified || "").slice(0, 10);
  const modifiedAt = String(dataset.dateModified || "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(reportDate) || !Number.isFinite(Date.parse(modifiedAt))) {
    return [];
  }

  const now = options.now instanceof Date ? options.now : new Date();
  const today = now.toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const reportAgeDays = Math.floor(
    (Date.parse(today + "T00:00:00Z") - Date.parse(reportDate + "T00:00:00Z")) / 86400000,
  );
  if (reportAgeDays < 0 || reportAgeDays > 2) return [];

  const updatedTime = new Date(modifiedAt).toLocaleTimeString("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "numeric",
    minute: "2-digit",
  }) + " IST";
  const parseAmounts = (value) => [...String(value || "").matchAll(
    /(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d{1,2})?)/gi,
  )].map((match) => Number(match[1].replace(/,/g, "")));

  const output = [];
  for (const detail of html.matchAll(/<details\b[^>]*>([\s\S]*?)<\/details>/gi)) {
    const block = detail[1];
    const heading = block.match(/<h3\b[^>]*>([\s\S]*?)<\/h3>/i);
    if (!heading) continue;

    const productName = cleanText(heading[1].split(/<span\b/i)[0]);
    const summaryHtml = (heading[1].match(/<span\b[^>]*>([\s\S]*?)<\/span>/i) || [])[1] || "";
    const summaryText = cleanText(summaryHtml);
    const summaryAmounts = parseAmounts(summaryText);
    const reportedShopCount = Number((summaryText.match(/(\d+)\s+shops?/i) || [])[1] || 0);
    if (!productName || summaryAmounts.length < 3 || !reportedShopCount) continue;

    const [lowest, highest, typical] = summaryAmounts;
    if (![lowest, typical, highest].every((value) => Number.isFinite(value) && value > 0)
        || lowest > typical || typical > highest) continue;

    const table = block.match(/<table\b[^>]*>([\s\S]*?)<\/table>/i);
    if (!table) continue;

    const shops = [];
    for (const rowMatch of table[1].matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)) {
      const cells = [...rowMatch[1].matchAll(/<td\b[^>]*>([\s\S]*?)<\/td>/gi)];
      if (cells.length < 2) continue;

      const anchor = cells[0][1].match(
        /<a\b[^>]*href=["']([^"']+)["'][^>]*>([\s\S]*?)<\/a>/i,
      );
      if (!anchor) continue;

      const subline = cells[0][1].match(/<span\b[^>]*>([\s\S]*?)<\/span>/i);
      const subtitle = cleanText(subline?.[1] || "");
      const locationParts = subtitle.split(/\s*[·•]\s*/);
      const priceText = cleanText(cells[1][1]);
      const shopAmounts = parseAmounts(priceText);
      const price = shopAmounts[0];
      if (!Number.isFinite(price) || price <= 0) continue;

      const packMatch = priceText.match(/for\s+([\d.]+)\s*(piece|pieces|kg|g|gram|grams|dozen)\b/i);
      const packPrice = shopAmounts.length > 1 ? shopAmounts[1] : null;
      const storeUrl = new URL(anchor[1], "https://thehoodapp.in").toString();
      const storeSlug = new URL(storeUrl).pathname.split("/").filter(Boolean).pop() || "";

      shops.push({
        id: storeSlug,
        name: cleanText(anchor[2]),
        area: locationParts[0] || "",
        productDescription: locationParts.slice(1).join(" · "),
        storeUrl,
        price,
        priceUnit: config.unit,
        packPrice: Number.isFinite(packPrice) ? packPrice : null,
        packQuantity: packMatch ? Number(packMatch[1]) : null,
        packUnit: packMatch ? packMatch[2].toLowerCase() : "",
        packDescription: packMatch ? packMatch[1] + " " + packMatch[2].toLowerCase() : "",
        sourcePriceText: priceText,
      });
    }

    if (!shops.length) continue;
    const idSlug = productName.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    output.push({
      id: config.itemType + "-" + idSlug,
      commodity: productName,
      geography: "Hyderabad, Telangana, India",
      city: "Hyderabad",
      category: config.itemType,
      source: "Hood",
      sourceUrl: config.url,
      reportDate,
      updatedAt: modifiedAt,
      updatedTime,
      lowest,
      typical,
      highest,
      unit: config.unit,
      displayUnit: config.unit,
      shopCount: shops.length,
      reportedShopCount,
      shops,
      rateMeaning: config.meaning
        + " Prices are the named shops' own listings. Delivery is not included.",
      isRetailPrice: true,
      priceLayer: "local_shop_retail",
    });
  }

  return output;
}


function parseHoodVegetableRates(html) {
  let dataset = null;
  for (const jsonLd of html.matchAll(
    /<script\b[^>]*type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi,
  )) {
    try {
      const structured = JSON.parse(jsonLd[1]);
      const graph = Array.isArray(structured["@graph"]) ? structured["@graph"] : [structured];
      dataset = graph.find((item) =>
        String(item["@type"] || "").toLowerCase() === "dataset",
      ) || null;
      if (dataset) break;
    } catch (_error) {
      continue;
    }
  }
  if (!dataset) return null;

  const reportDate = String(dataset?.temporalCoverage || dataset?.dateModified || "").slice(0, 10);
  const modifiedAt = String(dataset?.dateModified || "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(reportDate) || !Number.isFinite(Date.parse(modifiedAt))) {
    return null;
  }
  const istToday = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const reportAgeDays = Math.floor(
    (Date.parse(istToday + "T00:00:00Z") - Date.parse(reportDate + "T00:00:00Z")) / 86400000,
  );
  if (reportAgeDays < 0 || reportAgeDays > 3) return null;

  const captions = [...html.matchAll(/<caption\b[^>]*>([\s\S]*?)<\/caption>/gi)];
  const caption = captions.find((entry) =>
    cleanText(entry[1]).toLowerCase().includes("lowest, typical and highest price"),
  );
  if (!caption) return null;

  const captionIndex = caption.index ?? -1;
  const tableStart = html.lastIndexOf("<table", captionIndex);
  const tableEnd = html.indexOf("</table>", captionIndex);
  if (tableStart < 0 || tableEnd < 0) return null;
  const table = html.slice(tableStart, tableEnd);

  const amount = (cell) => {
    const text = cleanText(cell).replace(/,/g, " ");
    const match = text.match(/(?:₹|Rs\.?|INR)?\s*([0-9]+(?:\.[0-9]{1,2})?)/i);
    return match ? Number(match[1]) : null;
  };
  const items = [];

  for (const rowMatch of table.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)) {
    const row = rowMatch[1];
    const anchor = row.match(
      /<a\b[^>]*href=["']#([^"']+)["'][^>]*>([\s\S]*?)<\/a>/i,
    );
    if (!anchor) continue;

    const shopSpan = row.match(/<span\b[^>]*>([\s\S]*?)<\/span>/i);
    const shopMatch = cleanText(shopSpan?.[1] || "").match(/(\d+)\s+shops?/i);
    const cells = [...row.matchAll(/<td\b[^>]*>([\s\S]*?)<\/td>/gi)];
    if (!shopMatch || cells.length !== 3) continue;

    const slug = cleanText(anchor[1]).toLowerCase();
    const commodity = cleanText(anchor[2]);
    const shopCount = Number(shopMatch[1]);
    const lowest = amount(cells[0][1]);
    const typical = amount(cells[1][1]);
    const highest = amount(cells[2][1]);

    if (!slug || !commodity || shopCount < 3) continue;
    if (![lowest, typical, highest].every((value) => Number.isFinite(value) && value > 0)) continue;
    if (lowest > typical || typical > highest) continue;

    items.push({
      id: "hood-vegetable-" + slug,
      slug,
      commodity,
      displayName: commodity.replace(/\s*\([^)]*\)\s*$/, ""),
      geography: "Hyderabad, Telangana, India",
      city: "Hyderabad",
      category: "vegetable",
      source: "Hood",
      sourceUrl: HOOD_VEGETABLES,
      reportDate,
      updatedAt: modifiedAt,
      updatedTime: new Date(modifiedAt).toLocaleTimeString("en-IN", {
        timeZone: "Asia/Kolkata",
        hour: "numeric",
        minute: "2-digit",
      }) + " IST",
      lowest,
      typical,
      highest,
      price: typical,
      shopCount,
      unit: "kg",
      displayUnit: "kg",
      rateMeaning: "Typical shop selling price listed by participating Hyderabad retailers. This is not a Rythu Bazaar or wholesale quote.",
      isRetailPrice: true,
      priceLayer: "local_shop_retail",
    });
  }

  if (!items.length) return null;
  return {
    status: "ok",
    city: "Hyderabad",
    geography: "Hyderabad, Telangana, India",
    source: "Hood",
    sourceUrl: HOOD_VEGETABLES,
    reportDate,
    updatedAt: modifiedAt,
    updatedTime: new Date(modifiedAt).toLocaleTimeString("en-IN", {
      timeZone: "Asia/Kolkata",
      hour: "numeric",
      minute: "2-digit",
    }) + " IST",
    unit: "kg",
    items,
    rateMeaning: "Retailer-listed local selling prices normalized per kg. The typical price is the source-reported typical listing; the low and high values show the observed range. Prices exclude delivery.",
  };
}

async function fetchHoodVegetableRates() {
  try {
    const response = await fetch(HOOD_VEGETABLES, {
      headers: {
        "user-agent": "Mozilla/5.0 (compatible; PRICEPATHIndia/1.0)",
        accept: "text/html",
      },
      signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) throw new Error("Hood vegetables returned " + response.status);
    return parseHoodVegetableRates(await response.text());
  } catch (_error) {
    return null;
  }
}

let cachedHoodVegetableRates = null;
let cachedHoodVegetableRatesAt = 0;
let pendingHoodVegetableRates = null;
const HOOD_VEGETABLE_CACHE_MS = 5 * 60 * 1000;
const HOOD_VEGETABLE_STALE_MS = 6 * 60 * 60 * 1000;

export async function getHoodVegetableRates(options = {}) {
  const now = Date.now();
  if (!options.forceRefresh && cachedHoodVegetableRates
      && now - cachedHoodVegetableRatesAt < HOOD_VEGETABLE_CACHE_MS) {
    return cachedHoodVegetableRates;
  }
  if (!pendingHoodVegetableRates) {
    pendingHoodVegetableRates = fetchHoodVegetableRates()
      .then((data) => {
        if (data?.items?.length) {
          cachedHoodVegetableRates = data;
          cachedHoodVegetableRatesAt = Date.now();
          return data;
        }
        if (cachedHoodVegetableRates
            && Date.now() - cachedHoodVegetableRatesAt < HOOD_VEGETABLE_STALE_MS) {
          return { ...cachedHoodVegetableRates, status: "stale" };
        }
        return null;
      })
      .finally(() => {
        pendingHoodVegetableRates = null;
      });
  }
  return pendingHoodVegetableRates;
}

async function fetchHoodRates() {
  const results = await Promise.all(HOOD_PAGES.map(async (page) => {
    try {
      const response = await fetch(page.url, {
        headers: {
          "user-agent": "Mozilla/5.0 (compatible; PRICEPATHIndia/1.0)",
          accept: "text/html",
        },
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok) throw new Error("Hood returned " + response.status);
      return parseHoodCard(page, await response.text());
    } catch (_error) {
      return [];
    }
  }));
  return results.flat();
}

let cachedHoodRates = null;
let cachedHoodRatesAt = 0;
let pendingHoodRates = null;
const HOOD_RATE_CACHE_MS = 5 * 60 * 1000;
const HOOD_RATE_STALE_MS = 6 * 60 * 60 * 1000;

async function getHoodRates(options = {}) {
  const now = Date.now();
  if (!options.forceRefresh && cachedHoodRates
      && now - cachedHoodRatesAt < HOOD_RATE_CACHE_MS) {
    return cachedHoodRates;
  }
  if (!pendingHoodRates) {
    pendingHoodRates = fetchHoodRates()
      .then((items) => {
        if (items.length) {
          cachedHoodRates = items;
          cachedHoodRatesAt = Date.now();
          return items;
        }
        if (cachedHoodRates && Date.now() - cachedHoodRatesAt < HOOD_RATE_STALE_MS) {
          return cachedHoodRates.map((item) => ({ ...item, status: "stale" }));
        }
        return [];
      })
      .finally(() => {
        pendingHoodRates = null;
      });
  }
  return pendingHoodRates;
}

async function load(options = {}) {
  const [poultryResult, localShopRates, vegetableRates] = await Promise.all([
    fetchPoultry().then((value) => ({ value, error: null })).catch((error) => ({ value: null, error })),
    getHoodRates(options),
    getHoodVegetableRates(),
  ]);
  const poultry = poultryResult.value;
  if (!poultry && !localShopRates.length && !vegetableRates?.items?.length) {
    throw poultryResult.error || new Error("The public food-price publishers are temporarily unavailable.");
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
    localShopStatus: HOOD_PAGES.every((page) =>
      localShopRates.some((item) => item.category === page.itemType)
    ) ? "ok" : localShopRates.length ? "partial" : "unavailable",
    vegetableRates,
    vegetableRateStatus: vegetableRates?.status === "stale" ? "stale" : vegetableRates?.items?.length ? "ok" : "unavailable",
    fish: {
      available: true,
      source: "National Fisheries Development Board Â· Fish Market Price Information System",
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
      vegetableUrl: HOOD_VEGETABLES,
      description: "Retailer-listed local selling prices across shops. These are shop prices, not wholesale market rates.",
    },
    retrievedAt: new Date().toISOString(),
  };
}

export async function getNonvegData(options = {}) {
  const now = Date.now();
  if (!options.forceRefresh && cachedData && now - cachedAt < 5 * 60 * 1000) return cachedData;
  if (!pending) {
    pending = load(options)
      .then((data) => {
        cachedData = data;
        cachedAt = Date.now();
        return data;
      })
      .catch((error) => {
        // A refresh must not erase the last successful dated snapshot.
        if (!cachedData) throw error;
        const staleData = {
          ...cachedData,
          freshnessStatus: "stale",
          refreshError: "The latest publisher refresh failed; the last successful dated report is being kept.",
          vegetableRateStatus: cachedData.vegetableRates?.items?.length ? "stale" : "unavailable",
          vegetableRates: cachedData.vegetableRates
            ? { ...cachedData.vegetableRates, status: "stale" }
            : null,
          retrievedAt: new Date().toISOString(),
        };
        cachedData = staleData;
        cachedAt = Date.now();
        return staleData;
      })
      .finally(() => {
        pending = null;
      });
  }
  return pending;
}
