import { movementIntent, historicalAnswer } from "../lib/history-answer.js";
import { getNonvegData, getHoodVegetableRates } from "../lib/nonveg.js";
import { getFoodMarketRecords, canonicalState } from "../lib/market-prices.js";

const recentRequests = new Map();

function clean(value, limit = 500) {
  return String(value ?? "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, limit);
}

function readBody(body) {
  if (!body) return {};
  if (typeof body === "string") {
    try { return JSON.parse(body); } catch { return {}; }
  }
  return body;
}

function addRateLimit(ip) {
  const now = Date.now();
  const recent = (recentRequests.get(ip) || []).filter((time) => now - time < 60000);
  if (recent.length >= 6) return false;
  recent.push(now);
  recentRequests.set(ip, recent);
  return true;
}

function sourceFor(source) {
  const name = String(source || "").toUpperCase();
  if (name.includes("DOCA")) {
    return {
      label: "Department of Consumer Affairs · Price Monitoring",
      url: "https://consumeraffairs.gov.in/pages/price-monitoring-division",
    };
  }
  if (name.includes("CEDA")) {
    return {
      label: "CEDA Agri Market Data · Ashoka University",
      url: "https://ceda.ashoka.edu.in/agmarknet/",
    };
  }
  if (name.includes("AGMARK") || name.includes("OPEN DATA")) {
    return { label: "Government Open Data Platform · AGMARKNET", url: "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi" };
  }
  return { label: source || "Published market source", url: "https://pricepath-india-web.vercel.app/" };
}

function nonvegFallback(item, evidence) {
  if (item.sourceKind === "hood") {
    const typical = Number(evidence.typical || 0);
    const range = Number.isFinite(Number(evidence.lowest)) && Number.isFinite(Number(evidence.highest))
      ? " Listed shops range from ₹" + Number(evidence.lowest).toLocaleString("en-IN")
        + " to ₹" + Number(evidence.highest).toLocaleString("en-IN") + "."
      : "";
    const shops = evidence.shopCount == null ? "" : " This snapshot covers " + Number(evidence.shopCount) + " shops.";
    return evidence.commodity + " in " + evidence.city + " is typically listed at ₹"
      + typical.toLocaleString("en-IN") + " per " + (evidence.unit === "dozen" ? "dozen" : "kg")
      + " on " + evidence.reportDate + "." + range + shops
      + " These are retailer-set selling prices, not a wholesale or government rate. "
      + "This source provides a current snapshot rather than comparable price history, so it cannot confirm an increase or its cause. "
      + "Compare the same cut, quality and unit across shops, and check whether delivery charges are included.";
  }

  const price = Number(evidence.price || 0);
  const amount = evidence.change?.amount;
  const changeLine = amount == null
    ? "The provider has not supplied a comparable previous rate."
    : Math.abs(amount) < 0.005
      ? "The published rate is unchanged from the previous report."
      : "The published rate changed by " + (amount > 0 ? "+" : "−") + "₹" + Math.abs(amount).toFixed(2)
        + (evidence.displayUnit === "egg" ? " per egg" : " per kg live weight") + ".";
  const meaning = evidence.type === "egg"
    ? "This is an NECC-zone suggested wholesale reference, not a retail shop price."
    : "This is a live-bird trade rate, not the price of dressed chicken sold by a shop.";
  return item.commodity + " is reported at ₹" + price.toFixed(2) + " per "
    + evidence.displayUnit + " in " + evidence.city + " on " + evidence.reportDate + ". "
    + changeLine + " " + meaning
    + " The connected data does not include feed costs, farm supply, disease, transport or local shop margins, so it cannot confirm the exact reason for a change. "
    + "For household buying, compare like-for-like shop prices and cuts; do not use a live-bird or suggested wholesale quote as the price you should pay at a shop.";
}


export default async function handler(request, response) {
  response.setHeader("Cache-Control", "no-store");
  response.setHeader("X-Content-Type-Options", "nosniff");
  if (request.method !== "POST") {
    response.setHeader("Allow", "POST");
    return response.status(405).json({ error: "Method not allowed" });
  }

  const body = readBody(request.body);
  let item = body.item && typeof body.item === "object" ? body.item : {};
  let commodity = clean(item.commodity, 100);
  let geography = clean(item.geography, 180);
  const priceType = clean(item.price_type || item.priceType, 30);
  const question = clean(body.question, 420);
  if (question.length < 3) {
    return response.status(400).json({ error: "Enter a question about a food price." });
  }
  const forwarded = request.headers["x-forwarded-for"];
  const ip = Array.isArray(forwarded) ? forwarded[0] : String(forwarded || "unknown").split(",")[0].trim();
  if (!addRateLimit(ip || "unknown")) {
    return response.status(429).json({ error: "Please wait a moment before asking another question." });
  }

  if (movementIntent(question) && item.sourceKind === "produce" && item.commodity && item.geography && item.source && item.price_type && item.base_unit) {
    const base = String(process.env.PRICEPATH_API_BASE_URL || "").replace(/\/$/, "");
    try {
      const q = new URLSearchParams({source:"observed",commodity:item.commodity,geography:item.geography,price_type:item.price_type,limit:"500"});
      const upstream = await fetch(base+"/prices?"+q, {signal:AbortSignal.timeout(20000)});
      if (upstream.ok) {
        const result = historicalAnswer(await upstream.json(),item,/\b(year|1y)\b/i.test(question)?365:/\b(90|3 months)\b/i.test(question)?90:/\b(week|7 days)\b/i.test(question)?7:30);
        if(result) return response.status(200).json({...result,mode:"historical_analysis",aiAvailable:false,sources:[sourceFor(item.source)]});
      }
    } catch (_) {}
    return response.status(200).json({mode:"history_unavailable",aiAvailable:false,answer:"There are not enough accessible comparable dated observations to establish this price movement. No trend has been invented.",sources:[sourceFor(item.source)]});
  }
  let evidence = null;
  let sources = [];
  let fallback = "";
  let sourceKind = clean(item.sourceKind, 30);

  // A direct natural-language question is resolved against the newest source rows
  // for the visitor-selected state/district. A missing location never falls back elsewhere.
  if (!sourceKind && !commodity && body.location && typeof body.location === "object") {
    const selectedState = canonicalState(clean(body.location.state, 80));
    const selectedDistrict = clean(body.location.district, 100);
    if (!selectedState) {
      return response.status(400).json({ mode: "location_required", aiAvailable: false,
        answer: "Choose an Indian state and city or district before asking for a local price." });
    }
    let nationwideRecords;
    try {
      nationwideRecords = getFoodMarketRecords().items;
    } catch (_error) {
      return response.status(503).json({ mode: "source_unavailable", aiAvailable: false,
        answer: "The nationwide market snapshot is temporarily unavailable. Please try again after the next published update." });
    }
    const locationRecords = nationwideRecords.filter((row) => row.state === selectedState);
    const normalisePlace = (value) => String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
    const queryPlace = normalisePlace(selectedDistrict);
    const districtMatches = (row) => {
      if (!queryPlace) return true;
      const rowPlace = normalisePlace(row.district);
      if (queryPlace === "bangalore" || queryPlace === "bengaluru") return rowPlace === "bengaluru" || rowPlace === "bangalore";
      if (queryPlace === "mysore" || queryPlace === "mysuru") return rowPlace === "mysuru" || rowPlace === "mysore";
      return rowPlace === queryPlace;
    };
    const localRecords = locationRecords.filter(districtMatches);
    const questionKey = question.toLocaleLowerCase("en-IN");
    const knownCommodities = [...new Set(nationwideRecords.map((row) => row.displayName || row.commodity))]
      .sort((a, b) => b.length - a.length);
    const askedCommodity = clean(body.commodity, 100) || knownCommodities.find((name) =>
      questionKey.includes(String(name).toLocaleLowerCase("en-IN"))
    );
    if (!askedCommodity) {
      return response.status(200).json({ mode: "commodity_not_identified", aiAvailable: false,
        answer: "I could not identify the food item in that question. Please name an item such as tomato, onion, potato, rice or wheat. I will check it for " + (selectedDistrict ? selectedDistrict + ", " : "") + selectedState + "." });
    }
    commodity = askedCommodity;
    if (movementIntent(question)) {
      return response.status(200).json({mode:"history_unavailable",aiAvailable:false,answer:"Comparable local retail history for "+askedCommodity+" in "+(selectedDistrict || selectedState)+" is not available in the current snapshot. A current price alone cannot establish a change. Choose a national retail history card to view its separate historical chart."});
    }

    // Hyderabad has a separate retailer-listed feed. Prefer it when its report is fresh;
    // otherwise use the same-district AGMARKNET market observations below.
    let localRetailItem = null;
    if (selectedState === "Telangana" && queryPlace === "hyderabad") {
      try {
        const shopSnapshot = await getHoodVegetableRates();
        if (shopSnapshot?.status !== "stale") {
          localRetailItem = (shopSnapshot?.items || []).find((row) =>
            String(row.displayName || row.commodity).toLocaleLowerCase("en-IN")
              === String(askedCommodity).toLocaleLowerCase("en-IN")
          ) || null;
        }
      } catch (_error) {
        localRetailItem = null;
      }
    }
    if (localRetailItem) {
      item = { ...localRetailItem, sourceKind: "hood-vegetable" };
      sourceKind = "hood-vegetable";
      geography = "Hyderabad, Telangana, India";
    } else {
      const matches = localRecords.filter((row) =>
        String(row.displayName || row.commodity).toLocaleLowerCase("en-IN") === String(askedCommodity).toLocaleLowerCase("en-IN")
      );
      if (!matches.length) {
        return response.status(200).json({ mode: "no_local_report", aiAvailable: false,
          answer: "I could not find a recent " + askedCommodity + " market report for " + (selectedDistrict ? selectedDistrict + ", " : "") + selectedState + ". I will not substitute another city or a national average as this location's price.",
          sources: [{ label: "Government Open Data Platform - daily market prices", url: "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi" }] });
      }
      const latestDate = matches.reduce((latest, row) => row.reportDate > latest ? row.reportDate : latest, "");
    const latestMatches = matches.filter((row) => row.reportDate === latestDate)
      .sort((a, b) => a.modalPricePerKg - b.modalPricePerKg);
    const middle = Math.floor(latestMatches.length / 2);
    const medianRow = latestMatches[middle];
    const byMarket = new Map();
    for (const row of latestMatches) {
      if (!byMarket.has(row.market)) byMarket.set(row.market, []);
      byMarket.get(row.market).push(Number(row.modalPricePerKg));
    }
    const marketRates = [...byMarket.entries()].map(([market, values]) => {
      const ordered = values.sort((a, b) => a - b);
      const index = Math.floor(ordered.length / 2);
      const rate = ordered.length % 2 ? ordered[index] : (ordered[index - 1] + ordered[index]) / 2;
      return { market, rate };
    });
    const marketValues = marketRates.map((entry) => entry.rate).sort((a, b) => a - b);
    const marketMiddle = Math.floor(marketValues.length / 2);
    const medianModal = marketValues.length % 2
      ? marketValues[marketMiddle]
      : Number(((marketValues[marketMiddle - 1] + marketValues[marketMiddle]) / 2).toFixed(2));
    const lowModal = Math.min(...marketValues);
    const highModal = Math.max(...marketValues);
    const reportedLow = Math.min(...latestMatches.map((row) => Number(row.minPricePerKg)));
    const reportedHigh = Math.max(...latestMatches.map((row) => Number(row.maxPricePerKg)));
    const markets = marketRates.map((entry) => entry.market);
    const reportCount = latestMatches.length;
    const marketNames = markets.slice(0, 4).join(", ") + (markets.length > 4 ? " and others" : "");
    const locationSummary = markets.length > 1
      ? "Across " + markets.length + " distinct markets (" + reportCount + " variety/grade report rows) in "
        + (selectedDistrict ? selectedDistrict + ", " : "") + selectedState + " on " + latestDate
        + ", market modal rates ranged INR " + lowModal.toFixed(2) + " to INR " + highModal.toFixed(2)
        + " per kg. Markets: " + marketNames + ". Reported min-to-max range was INR "
        + reportedLow.toFixed(2) + " to INR " + reportedHigh.toFixed(2) + " per kg."
      : markets[0] + ": one market, " + reportCount + " variety/grade reports in "
        + (selectedDistrict ? selectedDistrict + ", " : "") + selectedState + " on " + latestDate
        + "; modal rates ranged INR " + lowModal.toFixed(2) + " to INR " + highModal.toFixed(2)
        + " per kg. Reported min-to-max range was INR " + reportedLow.toFixed(2)
        + " to INR " + reportedHigh.toFixed(2) + " per kg.";

      item = {
        ...medianRow,
        modalPricePerKg: medianModal,
        minPricePerKg: reportedLow,
        maxPricePerKg: reportedHigh,
        sourceKind: "agmarknet-market",
        locationSummary,
      };
      sourceKind = "agmarknet-market";
      geography = medianRow.geography;
    }
  }

  if (!commodity && !sourceKind) {
    return response.status(400).json({ mode: "location_required", aiAvailable: false,
      answer: "Choose a state/city and name the food item you want a price for." });
  }

  if (sourceKind === "poultry") {
    let data;
    try {
      data = await getNonvegData();
    } catch (_error) {
      return response.status(503).json({
        mode: "source_unavailable",
        aiAvailable: false,
        answer: "The dated poultry report is temporarily unavailable. Please open the source link on the price card and check its latest published rate.",
        sources: [{ label: "Egg & Chicken Rates", url: "https://eggandchickenrates.in/" }],
      });
    }
    const list = item.type === "egg" ? data.eggs : item.type === "broiler" ? data.broilers : data.cullBirds;
    const selected = (list || []).find((row) => row.id === clean(item.id, 100));
    if (!selected) {
      return response.status(404).json({ mode: "no_data", aiAvailable: false, answer: "That market rate is no longer in the current published report. Refresh the rates and try again." });
    }
    evidence = selected;
    fallback = nonvegFallback(item, selected);
    sources = [
      { label: "Egg & Chicken Rates · today's market card", url: selected.detailsUrl },
      { label: "How the publisher collects and checks rates", url: selected.methodologyUrl },
    ];
    if (selected.type === "egg") {
      sources.push({ label: "National Egg Coordination Committee", url: "https://www.e2necc.com/home/eggprice" });
    }
  } else if (sourceKind === "hood") {
    let data;
    try {
      data = await getNonvegData();
    } catch (_error) {
      return response.status(503).json({
        mode: "source_unavailable",
        aiAvailable: false,
        answer: "The local shop-price page is temporarily unavailable. Open the source page on the price card to check its latest listings.",
        sources: [{ label: "Hood local shop prices", url: "https://thehoodapp.in/price" }],
      });
    }
    const selected = (data.localShopRates || []).find((row) => row.id === clean(item.id, 100));
    if (!selected) {
      return response.status(404).json({
        mode: "no_data",
        aiAvailable: false,
        answer: "That local shop-price snapshot is no longer available. Refresh the prices and try again.",
      });
    }
    evidence = selected;
    const unit = selected.unit === "dozen" ? "per dozen" : "per kg";
    fallback = "The latest Hood shop-price snapshot for " + selected.commodity + " in "
      + selected.city + " is typically INR " + Number(selected.typical).toLocaleString("en-IN")
      + " " + unit + ", with a low-to-high range of INR "
      + Number(selected.lowest).toLocaleString("en-IN") + " to INR "
      + Number(selected.highest).toLocaleString("en-IN") + ". It covers "
      + (selected.shopCount == null ? "the live shops listed on Hood" : selected.shopCount + " local shops")
      + " and was updated " + selected.reportDate + (selected.updatedTime ? " at " + selected.updatedTime : "") + ". "
      + "These are retailer-set selling prices, not a wholesale or government market rate. "
      + "This source provides a current snapshot, not a comparable historical series, so RATEORA cannot confirm that the price increased or establish why it changed. "
      + "For a fair comparison, check the same cut and unit, compare more than one shop, and account for delivery charges.";
    sources = [
      { label: "Hood - live Hyderabad shop prices", url: selected.sourceUrl },
      { label: "How Hood compares local shop listings", url: "https://thehoodapp.in/price" },
    ];

  } else if (sourceKind === "hood-vegetable") {
    let data;
    try {
      data = await getHoodVegetableRates();
    } catch (_error) {
      data = null;
    }
    const selected = (data?.items || []).find((row) =>
      row.slug === clean(item.slug, 100) && row.reportDate === clean(item.reportDate, 10)
    );
    if (!selected || data?.status === "stale") {
      return response.status(404).json({
        mode: "no_data",
        aiAvailable: false,
        answer: "That local vegetable-shop snapshot is no longer current. Check the dated market report below or refresh the rates.",
        sources: [{ label: "Hood local vegetable listings", url: "https://thehoodapp.in/price/vegetables" }],
      });
    }
    evidence = selected;
    fallback = selected.displayName + " in Hyderabad is typically listed at ₹"
      + Number(selected.typical).toLocaleString("en-IN") + " per kg on " + selected.reportDate
      + ". The published low-to-high range is ₹" + Number(selected.lowest).toLocaleString("en-IN")
      + " to ₹" + Number(selected.highest).toLocaleString("en-IN")
      + " across " + selected.shopCount + " participating shops. These are retailer listings, not an official market price or a guaranteed quote from every kirana shop. "
      + "This is a current snapshot, not a comparable historical series, so it cannot confirm an increase or its cause. Compare the same quality and unit at nearby shops.";
    sources = [
      { label: "Hood · Hyderabad vegetable-shop prices", url: selected.sourceUrl },
    ];
  } else if (["agmarknet-market", "agmarknet-rbz"].includes(sourceKind)) {
    let data;
    try {
      data = getFoodMarketRecords();
    } catch (_error) {
      return response.status(503).json({
        mode: "source_unavailable",
        aiAvailable: false,
        answer: "The nationwide government market snapshot is unavailable. No substitute or estimated rate is being used.",
        sources: [{ label: "Government Open Data Platform · daily market prices", url: "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi" }],
      });
    }
    const selectedRow = (data.items || []).find((row) => row.id === clean(item.id, 180));
    if (!selectedRow) {
      return response.status(404).json({
        mode: "no_data",
        aiAvailable: false,
        answer: "That market report is no longer in the latest available snapshot. Check the selected location and try again.",
        sources: [{ label: "Government Open Data Platform · daily market prices", url: "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi" }],
      });
    }
    const requestedIds = Array.isArray(item.marketReportIds)
      ? item.marketReportIds.map((value) => clean(value, 180)).filter(Boolean).slice(0, 100)
      : [];
    const requestedIdSet = new Set(requestedIds);
    const groupedRows = requestedIdSet.has(selectedRow.id)
      ? (data.items || []).filter((row) => requestedIdSet.has(row.id)
        && row.commodity === selectedRow.commodity
        && row.state === selectedRow.state
        && row.district === selectedRow.district
        && row.reportDate === selectedRow.reportDate)
      : [selectedRow];
    const validRows = groupedRows.length ? groupedRows : [selectedRow];
    const sortedRows = [...validRows].sort((a, b) => a.modalPricePerKg - b.modalPricePerKg);
    const middle = Math.floor(sortedRows.length / 2);
    const byMarket = new Map();
    for (const row of validRows) {
      if (!byMarket.has(row.market)) byMarket.set(row.market, []);
      byMarket.get(row.market).push(Number(row.modalPricePerKg));
    }
    const marketRates = [...byMarket.entries()].map(([market, values]) => {
      const ordered = values.sort((a, b) => a - b);
      const index = Math.floor(ordered.length / 2);
      const modal = ordered.length % 2 ? ordered[index] : (ordered[index - 1] + ordered[index]) / 2;
      return { market, modal };
    });
    const marketSummary = marketRates.map((entry) =>
      entry.market + " ₹" + entry.modal.toFixed(2) + "/kg"
    ).join("; ");
    const marketModalValues = marketRates.map((entry) => entry.modal).sort((a, b) => a - b);
    const marketMiddle = Math.floor(marketModalValues.length / 2);
    const medianModal = marketModalValues.length % 2
      ? marketModalValues[marketMiddle]
      : Number(((marketModalValues[marketMiddle - 1] + marketModalValues[marketMiddle]) / 2).toFixed(2));
    const locationSummary = (byMarket.size > 1
      ? "Across " + byMarket.size + " markets in "
      : "At " + marketRates[0].market + " in ")
      + selectedRow.district + ", " + selectedRow.state + " on " + selectedRow.reportDate
      + ": " + marketSummary + ". Market-level modal values ranged ₹" + Math.min(...marketModalValues).toFixed(2)
      + "–₹" + Math.max(...marketModalValues).toFixed(2) + "/kg across " + validRows.length + " report rows.";
    const selected = {
      ...sortedRows[middle],
      modalPricePerKg: medianModal,
      minPricePerKg: Math.min(...validRows.map((row) => Number(row.minPricePerKg))),
      maxPricePerKg: Math.max(...validRows.map((row) => Number(row.maxPricePerKg))),
      marketCount: byMarket.size,
      reportCount: validRows.length,
      locationSummary,
    };
    evidence = selected;
    fallback = "Government of India AGMARKNET reports for " + selected.commodity + " in "
      + selected.district + ", " + selected.state + " record a median modal market rate of ₹"
      + Number(selected.modalPricePerKg).toLocaleString("en-IN") + " per kg on " + selected.reportDate
      + ". " + locationSummary + " The reported min-to-max range across these reports is ₹"
      + Number(selected.minPricePerKg).toLocaleString("en-IN") + " to ₹"
      + Number(selected.maxPricePerKg).toLocaleString("en-IN")
      + " per kg. The source reports rupees per quintal; RATEORA divides by 100 to show rupees per kg. "
      + "These are market references, not guaranteed retail-shop prices. The reports do not establish why a price is at this level.";
    sources = [
      { label: "Government Open Data Platform · current daily market prices", url: selected.sourceUrl },
      { label: "AGMARKNET · agricultural market information", url: "https://agmarknet.gov.in/" },
    ];
  } else {
    // Resolve the exact selected series on Render, where the Gemini key is held.
    const apiBase = String(process.env.PRICEPATH_API_BASE_URL || "").replace(/\/$/, "");
    if (!apiBase) {
      return response.status(503).json({
        mode: "not_configured",
        aiAvailable: false,
        answer: "The price evidence service is not connected on this deployment.",
      });
    }

    const query = new URLSearchParams({
      commodity,
      source: "observed",
      price_type: priceType || "retail",
      question,
    });
    if (geography) query.set("geography", geography);
    if (item.source) query.set("data_source", clean(item.source, 100));
    if (item.base_unit || item.baseUnit) query.set("base_unit", clean(item.base_unit || item.baseUnit, 40));
    if (item.latest_date) query.set("expected_latest_date", clean(item.latest_date, 10));
    if (item.previous_date) query.set("expected_previous_date", clean(item.previous_date, 10));

    try {
      const bridgeToken = process.env.AI_EXPLAIN_BRIDGE_TOKEN || "";
      const proxyHeaders = {
        accept: "application/json",
        ...(bridgeToken ? { "X-Pricepath-AI-Bridge-Token": bridgeToken } : {}),
        ...(request.headers?.["x-forwarded-for"]
          ? { "x-forwarded-for": request.headers["x-forwarded-for"] }
          : {}),
      };
      const upstream = await fetch(apiBase + "/analytics/explain?" + query.toString(), {
        headers: proxyHeaders,
        signal: AbortSignal.timeout(30000),
      });
      const result = await upstream.json().catch(() => ({}));
      if (!upstream.ok) {
        return response.status(upstream.status === 429 ? 429 : 502).json({
          error: clean(result?.detail || "The explanation service could not be reached.", 240),
        });
      }
      return response.status(200).json({
        mode: result.mode || "deterministic_fallback",
        aiAvailable: Boolean(result.ai_available),
        model: result.model || null,
        answer: result.explanation || "The matching report does not contain enough information to answer that yet.",
        sources: [sourceFor(item.source)],
        evidence: result.evidence || null,
      });
    } catch (error) {
      console.error("PRICEPATH_EXPLAIN_BACKEND_FAILURE", error?.name || "Error");
      return response.status(200).json({
        mode: "evidence_unavailable",
        aiAvailable: false,
        answer: "I couldn't retrieve the exact dated price evidence just now. Please refresh the rates and try again.",
        sources: [sourceFor(item.source)],
      });
    }
  }

  if (["poultry", "hood", "hood-vegetable", "agmarknet-rbz", "agmarknet-market"].includes(sourceKind)) {
    const apiBase = String(process.env.PRICEPATH_API_BASE_URL || "").replace(/\/$/, "");
    const bridgeToken = process.env.AI_EXPLAIN_BRIDGE_TOKEN || "";
    if (apiBase && bridgeToken) {
      const latestPrice = sourceKind === "poultry"
        ? Number(evidence.price)
        : sourceKind === "hood" || sourceKind === "hood-vegetable"
          ? Number(evidence.typical)
          : Number(evidence.modalPricePerKg);
      const baseUnit = sourceKind === "poultry"
        ? (evidence.type === "egg" ? "egg" : "kg live weight")
        : sourceKind === "hood" && evidence.unit === "dozen" ? "dozen" : "kg";
      const isMarketReport = sourceKind === "agmarknet-rbz" || sourceKind === "agmarknet-market";
      const sourceContext = isMarketReport
        ? clean(evidence.locationSummary, 230)
          + " AGMARKNET prices are published in ₹/quintal and converted to ₹/kg. This modal is a market reference, not a retail-shop price."
        : sourceKind === "hood" || sourceKind === "hood-vegetable"
          ? "Retailer-listed local selling prices. The typical listed rate and low-to-high range describe a current shop snapshot, not a verified historical change. Delivery charges may not be included."
          : evidence.type === "egg"
            ? "This is an NECC-zone suggested wholesale egg reference, not a retail shop price."
            : "This is a live-bird poultry trade rate, not the price of dressed chicken sold at a shop.";
      try {
        const upstream = await fetch(apiBase + "/analytics/explain-external", {
          method: "POST",
          headers: {
            "content-type": "application/json",
            "X-Pricepath-AI-Bridge-Token": bridgeToken,
            ...(request.headers?.["x-forwarded-for"]
              ? { "x-forwarded-for": request.headers["x-forwarded-for"] }
              : {}),
          },
          body: JSON.stringify({
            source_kind: sourceKind,
            commodity: evidence.displayName || evidence.commodity,
            geography: evidence.geography || evidence.city,
            latest_price: latestPrice,
            base_unit: baseUnit,
            report_date: evidence.reportDate,
            source: isMarketReport ? "Government Open Data Platform / AGMARKNET" : sourceKind === "hood" || sourceKind === "hood-vegetable" ? "Hood local shop listings" : "Egg & Chicken Rates",
            context: clean(sourceContext + (evidence.rateMeaning ? " " + clean(evidence.rateMeaning, 240) : ""), 420),
            price_range_low: ["hood", "hood-vegetable"].includes(sourceKind) ? Number(evidence.lowest) : isMarketReport ? Number(evidence.minPricePerKg) : undefined,
            price_range_high: ["hood", "hood-vegetable"].includes(sourceKind) ? Number(evidence.highest) : isMarketReport ? Number(evidence.maxPricePerKg) : undefined,
            shop_count: ["hood", "hood-vegetable"].includes(sourceKind) && evidence.shopCount != null ? Number(evidence.shopCount) : undefined,
            question,
          }),
          signal: AbortSignal.timeout(30000),
        });
        const result = await upstream.json().catch(() => ({}));
        if (upstream.ok) {
          return response.status(200).json({
            mode: result.mode || "deterministic_fallback",
            aiAvailable: Boolean(result.ai_available),
            model: result.model || null,
            answer: result.explanation || fallback,
            sources,
            evidence: result.evidence || evidence,
          });
        }
        console.error("PRICEPATH_EXTERNAL_EXPLAIN_REJECTED", upstream.status);
      } catch (error) {
        console.error("PRICEPATH_EXTERNAL_EXPLAIN_FAILURE", error?.name || "Error");
      }
    }
  }

  return response.status(200).json({
    mode: "deterministic_fallback",
    aiAvailable: false,
    answer: fallback + "\n\nThe model service is not connected right now. The dated publisher information above is still available.",
    sources,
    evidence,
  });
}