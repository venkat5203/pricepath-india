import { canonicalState, getVegetableMarketRates } from "../lib/market-prices.js";

export default async function handler(request, response) {
  response.setHeader("X-Content-Type-Options", "nosniff");
  const forceRefresh = String(request.query?.refresh || "") === "1";
  response.setHeader("Cache-Control", forceRefresh ? "no-store" : "public, s-maxage=900, stale-while-revalidate=1800");
  if (request.method !== "GET") {
    response.setHeader("Allow", "GET");
    return response.status(405).json({ status: "method_not_allowed", error: "Method not allowed" });
  }

  try {
    const data = await getVegetableMarketRates({ forceRefresh });
    const selectedState = canonicalState(String(request.query?.state || "").slice(0, 100));
    const scoped = selectedState ? { ...data, selectedState, items: data.items.filter(item => item.state === selectedState) } : data;
    return response.status(200).json(scoped);
  } catch (error) {
    const message = String(error?.message || "Unknown failure")
      .replace(/api-key=[^&\s]+/gi, "api-key=[redacted]")
      .replace(/https?:\/\/[^\s?]+\?[^\s]+/gi, "[request-url-redacted]")
      .slice(0, 240);
    console.error(
      "RATEORA_NATIONWIDE_MARKET_SNAPSHOT_LOAD_FAILURE",
      error?.name || "Error",
      message,
      error?.cause?.code || "",
    );
    return response.status(502).json({
      status: "unavailable",
      isAvailable: false,
      geography: "India",
      items: [],
      error: "The published nationwide market snapshot could not be loaded. No substitute or estimated price is being shown.",
    });
  }
}
