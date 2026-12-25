import test from "node:test";
import assert from "node:assert/strict";
import {makeBasketSummary,budgetCoverage} from "../web/lib/basket-summary.js";
const result={status:"ok",geography:"India",latest_observation_date:"2026-12-24",priced_items:1,selected_items:2,current_basket_cost:100,compared_items:1,additional_cost:10,line_items:[{commodity:"Rice",quantity:2,base_unit:"kg",current_cost:100,current_observation_date:"2026-12-24"}],unavailable_items:[{commodity:"Eggs",reason:"unavailable"}]};
test("shared summary explicitly discloses coverage and dates",()=>{
  const summary=makeBasketSummary(result);
  assert.match(summary,/1 of 2/);
  assert.match(summary,/2026-12-24/);
  assert.match(summary,/Eggs/);
  assert.match(summary,/not shop quotations/);
  assert.equal(makeBasketSummary(null),null);
});
test("budget coverage remains incomplete for partially priced basket",()=>{
  assert.deepEqual(budgetCoverage(result,150),{subtotal:100,budget:150,complete:false,difference:50});
  assert.equal(budgetCoverage(result,0),null);
});
