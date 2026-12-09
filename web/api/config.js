export default function handler(request, response) {
  response.setHeader("Cache-Control", "no-store");
  const oidcHeader = request.headers?.["x-vercel-oidc-token"] || request.headers?.get?.("x-vercel-oidc-token");
  response.status(200).json({
    apiBaseUrl: process.env.PRICEPATH_API_BASE_URL || "",
    aiAuthReady: Boolean(process.env.VERCEL_OIDC_TOKEN || oidcHeader || process.env.AI_GATEWAY_API_KEY),
    aiModel: process.env.AI_GATEWAY_MODEL || "openai/gpt-5.4-mini",
  });
}
