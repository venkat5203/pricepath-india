import { test } from 'node:test';
import assert from 'node:assert/strict';
import { movementIntent, historicalAnswer } from '../web/lib/history-answer.js';
const item={commodity:'Tomato',geography:'India',source:'DOCA',price_type:'retail',base_unit:'kg'};
const row=(observed_date,price_value,extra={})=>({...item,observed_date,price_value,...extra});
test('history answers compare only matching dated observations',()=>{const result=historicalAnswer([row('2026-12-06',40),row('2026-12-13',30),row('2026-12-12',1,{geography:'Hyderabad'})],item,7);assert.equal(result.chart.points.length,2);assert.match(result.answer,/25.00%/);});
test('no fabricated trend with a single observation',()=>assert.equal(historicalAnswer([row('2026-12-13',30)],item),null));
test('movement questions differ from price lookup',()=>{assert.equal(movementIntent('What changed this week?'),true);assert.equal(movementIntent('What is the price today?'),false);});
