export default function handler(request, response) {
  response.setHeader("Cache-Control", "no-store");
  const bridgeReady = Boolean(
    process.env.PRICEPATH_API_BASE_URL && process.env.AI_EXPLAIN_BRIDGE_TOKEN
  );
  response.status(200).json({
    apiBaseUrl: process.env.PRICEPATH_API_BASE_URL || "",
    aiAuthReady: bridgeReady,
    aiProvider: "Google Gemini",
    aiModel: process.env.PRICEPATH_AI_MODEL || "gemini-3.5-flash-lite",
  });
}
