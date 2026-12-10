import { getVegetableMarketRates } from "../lib/market-prices.js";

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
    return response.status(200).json(data);
  } catch (error) {
    const message = String(error?.message || "Unknown failure")
      .replace(/api-key=[^&\s]+/gi, "api-key=[redacted]")
      .replace(/https?:\/\/[^\s?]+\?[^\s]+/gi, "[request-url-redacted]")
      .slice(0, 240);
    console.error(
      "PRICEPATH_VEGETABLE_MARKET_FEED_FAILURE",
      error?.name || "Error",
      message,
      error?.cause?.code || "",
    );
    return response.status(502).json({
      status: "unavailable",
      isAvailable: false,
      geography: "Hyderabad area, Telangana, India",
      items: [],
      error: "The official Rythu Bazaar market feed could not be refreshed. No substitute or estimated price is being shown.",
    });
  }
}
