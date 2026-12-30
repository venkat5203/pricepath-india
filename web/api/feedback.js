const MODES = new Set(["ai", "evidence", "history"]);
const RATINGS = new Set(["helpful", "not_helpful", "unsupported_cause"]);

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  if(req.method !== "POST") { res.setHeader("Allow","POST"); return res.status(405).json({error:"Method not allowed"}); }
  const body = typeof req.body === "string" ? (()=>{try{return JSON.parse(req.body)}catch{return {}}})() : (req.body || {});
  if(typeof body.vote_id !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(body.vote_id) ||
    !MODES.has(body.mode) || !RATINGS.has(body.rating)) return res.status(400).json({error:"Invalid feedback"});
  const base = process.env.PRICEPATH_API_BASE_URL;
  const token = process.env.AI_EXPLAIN_BRIDGE_TOKEN;
  if(!base || !token) return res.status(503).json({error:"Feedback unavailable"});
  try {
    const upstream=await fetch(new URL("/analytics/feedback",base), {
      method:"POST",headers:{"Content-Type":"application/json","X-Pricepath-AI-Bridge-Token":token},
      body:JSON.stringify({vote_id:body.vote_id,mode:body.mode,rating:body.rating}),
      signal:AbortSignal.timeout(10000)
    });
    if(upstream.status===429) return res.status(429).json({error:"Feedback limit reached"});
    if(!upstream.ok) return res.status(503).json({error:"Feedback unavailable"});
    const data=await upstream.json();
    return res.status(200).json({status:data.status});
  } catch { return res.status(503).json({error:"Feedback unavailable"}); }
}
