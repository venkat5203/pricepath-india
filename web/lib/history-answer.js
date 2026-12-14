export function movementIntent(question) {
  return /\b(chang(?:e|ed|es)|trend|history|historical|graph|chart|movement|rise|rose|fall|fell|drop|dropped|increase|decrease|spike|week|month|compare)\b/i.test(question);
}
export function historicalAnswer(rows, item, days=30) {
  const matches = rows.filter(r => r.commodity === item.commodity && r.geography === item.geography && r.source === item.source && r.price_type === item.price_type && r.base_unit === item.base_unit && !r.is_simulated && r.quality_status !== "invalid" && Number.isFinite(Number(r.price_value)) && Number(r.price_value)>0 && /^\d{4}-\d{2}-\d{2}$/.test(r.observed_date));
  const unique = new Map(matches.map(r=>[r.observed_date, Number(r.price_value)]));
  const all = [...unique].sort((a,b)=>a[0].localeCompare(b[0]));
  if (!all.length) return null;
  const end = Date.parse(all.at(-1)[0]);
  const points = all.filter(([d])=>Date.parse(d)>=end-days*86400000).map(([date,price])=>({date,price}));
  if(points.length<2) return null;
  const first=points[0], last=points.at(-1), change=last.price-first.price;
  const fmt=n=>n.toFixed(2);
  return {answer:`${item.commodity} in ${item.geography}: ${change<0?'fell':change>0?'rose':'was unchanged'} by ${Math.abs(change).toFixed(2)} rupees per ${item.base_unit} (${fmt(Math.abs(change/first.price*100))}%) from ${first.date} to ${last.date}. Latest reported price: Rs ${fmt(last.price)}. These are ${item.price_type} observations, not a forecast. The cause is not established by price history alone.`, chart:{points,unit:item.base_unit,source:item.source,geography:item.geography}};
}
