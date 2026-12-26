export function makeBasketSummary(result, money = v => "INR " + Number(v).toFixed(2)) {
  if (!result || result.status !== "ok" || !Array.isArray(result.line_items)) return null;
  const lines = [
    "Daily Basket — reported price estimate",
    "Geography: " + result.geography,
    "Newest report: " + result.latest_observation_date,
    "Priced items: " + result.priced_items + " of " + result.selected_items,
    "Reported subtotal: " + money(result.current_basket_cost),
    "Comparison: " + result.compared_items + " of " + result.selected_items + " items matched",
  ];
  if (result.additional_cost != null) lines.push("Matched cost change: " + money(result.additional_cost));
  for (const item of result.line_items) {
    lines.push(item.commodity + ": " + item.quantity + " " + item.base_unit + " — " +
      money(item.current_cost) + " (" + item.current_observation_date + ")");
  }
  if (result.unavailable_items?.length) lines.push("Unavailable or not comparable: " +
    result.unavailable_items.map(item => item.commodity).join(", "));
  lines.push("Reported averages, not shop quotations. Unpriced items are excluded.");
  return lines.join("\n");
}

export function budgetCoverage(result, budget) {
  if (!result || result.status !== "ok" || !Number.isFinite(budget) || budget <= 0) return null;
  const subtotal = Number(result.current_basket_cost);
  if (!Number.isFinite(subtotal)) return null;
  const complete = Number(result.priced_items) === Number(result.selected_items);
  return { subtotal, budget, complete, difference: budget - subtotal };
}
