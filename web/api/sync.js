export default async function handler(request, response) {
  if (request.method !== "POST") { response.setHeader("Allow", "POST"); return response.status(405).json({ error: "Method not allowed" }); }
  const base = process.env.PRICEPATH_API_BASE_URL;
  const token = process.env.PRICEPATH_WRITE_TOKEN;
  if (!base || !token) return response.status(503).json({ error: "API URL or write token is not configured." });
  try {
    const upstream = await fetch(new URL("/sync", base), { method: "POST", headers: { "X-Pricepath-Write-Token": token } });
    const body = await upstream.text();
    response.status(upstream.status).setHeader("Content-Type", upstream.headers.get("content-type") || "application/json");
    return response.send(body);
  } catch {
    return response.status(502).json({ error: "Unable to reach PRICEPATH API." });
  }
}
