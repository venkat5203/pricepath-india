import { getNonvegData } from "../lib/nonveg.js";
import { getVegetableMarketRates } from "../lib/market-prices.js";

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
  const item = body.item && typeof body.item === "object" ? body.item : {};
  const commodity = clean(item.commodity, 100);
  const geography = clean(item.geography, 120);
  const priceType = clean(item.price_type || item.priceType, 30);
  const question = clean(body.question, 420);
  if (!commodity || question.length < 3) {
    return response.status(400).json({ error: "Choose a price and enter a question." });
  }
  const forwarded = request.headers["x-forwarded-for"];
  const ip = Array.isArray(forwarded) ? forwarded[0] : String(forwarded || "unknown").split(",")[0].trim();
  if (!addRateLimit(ip || "unknown")) {
    return response.status(429).json({ error: "Please wait a moment before asking another question." });
  }

  let evidence = null;
  let sources = [];
  let fallback = "";
  const sourceKind = clean(item.sourceKind, 30);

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
      data = await getNonvegData();
    } catch (_error) {
      return response.status(503).json({
        mode: "source_unavailable",
        aiAvailable: false,
        answer: "The local vegetable-shop report is temporarily unavailable. Refresh the price card and try again.",
        sources: [{ label: "Hood local vegetable listings", url: "https://thehoodapp.in/price/vegetables" }],
      });
    }
    const selected = (data.vegetableRates?.items || []).find((row) =>
      row.slug === clean(item.slug, 100) && row.reportDate === clean(item.reportDate, 10)
    );
    if (!selected) {
      return response.status(404).json({
        mode: "no_data",
        aiAvailable: false,
        answer: "That local vegetable-shop snapshot is no longer in the current report. Refresh the prices and try again.",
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
  } else if (sourceKind === "agmarknet-rbz") {
    let data;
    try {
      data = await getVegetableMarketRates();
    } catch (_error) {
      return response.status(503).json({
        mode: "source_unavailable",
        aiAvailable: false,
        answer: "The official Rythu Bazaar market report could not be refreshed. No substitute or estimated rate is being used.",
        sources: [{ label: "Government Open Data Platform · daily market prices", url: "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi" }],
      });
    }
    const selected = (data.items || []).find((row) => row.id === clean(item.id, 180));
    if (!selected) {
      return response.status(404).json({
        mode: "no_data",
        aiAvailable: false,
        answer: "That Rythu Bazaar report is no longer in the latest available feed. Refresh the market rates and try again.",
        sources: [{ label: "Government Open Data Platform · daily market prices", url: "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi" }],
      });
    }
    evidence = selected;
    fallback = "The Government of India market report for " + selected.commodity + " at "
      + selected.market + " (" + selected.district + ") records a modal market rate of ₹"
      + Number(selected.modalPricePerKg).toLocaleString("en-IN") + " per kg on " + selected.reportDate
      + ". The reported market range is ₹" + Number(selected.minPricePerKg).toLocaleString("en-IN")
      + " to ₹" + Number(selected.maxPricePerKg).toLocaleString("en-IN")
      + " per kg. The source gives rupees per quintal; PRICEPATH divides by 100 to show rupees per kg. This is a market-committee report, not a guaranteed price at every individual stall. The single report does not establish why the price is at this level.";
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

  if (["poultry", "hood", "hood-vegetable", "agmarknet-rbz"].includes(sourceKind)) {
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
      const sourceContext = sourceKind === "agmarknet-rbz"
        ? "Government AGMARKNET market report for " + evidence.market + ", " + evidence.district
          + ". The source values are rupees per quintal; PRICEPATH converts them to rupees per kg by dividing by 100. Modal is the market-reported modal rate, not the price guaranteed by every individual stall."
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
            source: sourceKind === "agmarknet-rbz" ? "Government Open Data Platform / AGMARKNET" : sourceKind === "hood" || sourceKind === "hood-vegetable" ? "Hood local shop listings" : "Egg & Chicken Rates",
            context: sourceContext + (evidence.rateMeaning ? " " + clean(evidence.rateMeaning, 240) : ""),
            price_range_low: ["hood", "hood-vegetable"].includes(sourceKind) ? Number(evidence.lowest) : sourceKind === "agmarknet-rbz" ? Number(evidence.minPricePerKg) : undefined,
            price_range_high: ["hood", "hood-vegetable"].includes(sourceKind) ? Number(evidence.highest) : sourceKind === "agmarknet-rbz" ? Number(evidence.maxPricePerKg) : undefined,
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