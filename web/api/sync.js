export default async function handler(request, response) {
  if (request.method !== "POST") {
    response.setHeader("Allow", "POST");
    return response.status(405).json({ error: "Method not allowed" });
  }

  const base = process.env.PRICEPATH_API_BASE_URL;
  if (!base) {
    return response.status(503).json({ error: "PRICEPATH_API_BASE_URL is not configured." });
  }

  try {
    // The backend rate-limits this public-data refresh and prevents concurrent runs.
    const upstream = await fetch(new URL("/sync", base), { method: "POST" });
    const body = await upstream.text();
    response.status(upstream.status);
    response.setHeader("Cache-Control", "no-store");
    response.setHeader("Content-Type", upstream.headers.get("content-type") || "application/json");
    if (upstream.headers.has("retry-after")) {
      response.setHeader("Retry-After", upstream.headers.get("retry-after"));
    }
    return response.send(body);
  } catch {
    return response.status(502).json({ error: "Unable to reach PRICEPATH API." });
  }
}
