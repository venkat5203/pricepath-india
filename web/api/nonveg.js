import { getNonvegData } from "../lib/nonveg.js";

export default async function handler(request, response) {
  const forceRefresh = String(request.query?.refresh || "") === "1";
  response.setHeader("Cache-Control", forceRefresh ? "no-store" : "s-maxage=300, stale-while-revalidate=900");
  response.setHeader("X-Content-Type-Options", "nosniff");
  if (request.method !== "GET") {
    response.setHeader("Allow", "GET");
    return response.status(405).json({ error: "Method not allowed" });
  }
  try {
    const data = await getNonvegData({ forceRefresh });
    return response.status(200).json(data);
  } catch (_error) {
    return response.status(502).json({
      status: "unavailable",
      message: "The food-price publishers did not return a usable dated report. Open the source pages to check their latest listings.",
      sourceUrl: "https://eggandchickenrates.in/",
      fish: {
        available: true,
        source: "National Fisheries Development Board · Fish Market Price Information System",
        url: "https://fmpisnfdb.in/prices/dashboard",
        telanganaMarketList: "https://fmpisnfdb.in/markets/listing/25",
        limitation: "Fish rates are market- and size-specific. Check the update date on the official portal.",
      },
      localShopPrices: {
        city: "Hyderabad",
        source: "Hood",
        url: "https://thehoodapp.in/price",
        chickenUrl: "https://thehoodapp.in/price/chicken",
        muttonUrl: "https://thehoodapp.in/price/mutton",
      },
    });
  }
}
