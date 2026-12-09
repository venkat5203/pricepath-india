export default function handler(_request, response) {
  response.setHeader("Cache-Control", "no-store");
  response.status(200).json({ apiBaseUrl: process.env.PRICEPATH_API_BASE_URL || "" });
}
