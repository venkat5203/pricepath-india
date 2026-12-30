import { chromium } from "playwright";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import path from "node:path";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../web/", import.meta.url));
const fixtureDate="2026-12-24";
const row={commodity:"Onion",geography:"India",price_type:"retail",base_unit:"kg",source:"DOCA_PRICE_MONITORING",market_level:"national_average",quality_status:"valid",price_value:44,observed_date:fixtureDate,is_simulated:0};
const item={...row,latest_price:44,latest_date:fixtureDate,previous_price:40,previous_date:"2026-12-17",change_pct:10,history:[{date:"2026-12-17",price:40},{date:fixtureDate,price:44}]};
const rice={...row,commodity:"Rice",price_value:50};
const stats={status:"ok",series:[{source:"DOCA_PRICE_MONITORING",market_level:"national_average",kind:"price",latest_observed_date:fixtureDate,last_retrieved_at:fixtureDate,status:"current"}],note:"Freshness is a source-cadence indicator."};
const contentTypes={".html":"text/html",".js":"text/javascript",".css":"text/css",".json":"application/json",".svg":"image/svg+xml",".jpg":"image/jpeg",".png":"image/png",".webmanifest":"application/manifest+json"};
const server=createServer(async (req,res)=>{
  const url=new URL(req.url,"http://localhost");
  const send=(v)=>{res.writeHead(200,{"Content-Type":"application/json"});res.end(JSON.stringify(v));};
  try {
    if(url.pathname==="/api/config")return send({apiBaseUrl:"http://127.0.0.1:"+server.address().port,aiAuthReady:true});
    if(url.pathname==="/analytics/weekly-briefing")return send({as_of_date:fixtureDate,retail_prices:[item,{...item,commodity:"Rice",latest_price:50}],wholesale_prices:[{...item,price_type:"wholesale",latest_price:35}]});
    if(url.pathname==="/prices")return send([row,rice,{...row,price_value:40,observed_date:"2026-12-17"}]);
    if(url.pathname==="/analytics/basket") {
      let body="";for await(const chunk of req)body+=chunk;
      const q=JSON.parse(body).quantities;
      const line_items=Object.entries(q).map(([commodity,quantity])=>({commodity,quantity,base_unit:"kg",current_unit_price:commodity==="Rice"?50:44,current_cost:quantity*(commodity==="Rice"?50:44),current_observation_date:fixtureDate,difference:2,comparison_observation_date:"2026-12-17"}));
      return send({status:"ok",geography:"India",latest_observation_date:fixtureDate,comparison_target_date:"2026-12-17",current_basket_cost:line_items.reduce((a,x)=>a+x.current_cost,0),additional_cost:2,selected_items:line_items.length,priced_items:line_items.length,compared_items:line_items.length,comparison_complete:true,line_items,unavailable_items:[]});
    }
    if(url.pathname==="/sources/status")return send(stats);
    if(url.pathname==="/api/ask")return send({answer:"Fixture-only source-grounded explanation.",mode:"deterministic_fallback",aiAvailable:false,sources:[{label:"DoCA",url:"https://consumeraffairs.gov.in/"}]});
    if(url.pathname==="/health")return send({status:"ok",feedback_supported:true});
    if(url.pathname==="/api/feedback")return send({status:"recorded"});
    if(url.pathname==="/api/nonveg")return send({eggs:[],broilers:[],hood:[],sources:[]});
    if(url.pathname==="/api/vegetable-market")return send({records:[],markets:[],locations:[],state:"Telangana"});
    if(url.pathname.startsWith("/analytics/")||url.pathname==="/filters"||url.pathname==="/metrics")return send({});
    const requested=path.resolve(root,"."+ (url.pathname==="/" ? "/index.html":url.pathname));
    if(!requested.startsWith(path.resolve(root)+path.sep)) {res.writeHead(403);return res.end();}
    const content=await readFile(requested);
    res.writeHead(200,{"Content-Type":contentTypes[path.extname(requested)]||"application/octet-stream"});res.end(content);
  } catch(e){res.writeHead(404);res.end("Not found");}
});
await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
const base="http://127.0.0.1:"+server.address().port;
const browser=await chromium.launch({headless:true,...(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})});
try {
  const context=await browser.newContext({viewport:{width:1280,height:900},permissions:["clipboard-read","clipboard-write"]});
  await context.route("**/*",r=>r.request().url().startsWith(base)?r.continue():r.abort());
  const page=await context.newPage();
  const pageErrors=[];page.on("pageerror",e=>pageErrors.push(e.message));
  await page.goto(base);
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(()=>document.activeElement.className),"skip-content");
  await page.keyboard.press("Enter");
  assert.equal(await page.evaluate(()=>document.activeElement.id),"main-content");
  await page.emulateMedia({reducedMotion:"reduce"});
  assert.equal(await page.evaluate(()=>getComputedStyle(document.documentElement).scrollBehavior),"auto");
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.locator("#priceCards").getByText("Onion",{exact:true}).waitFor({timeout:25000});
  await page.locator("#priceSearch").fill("rice");
  assert.equal(await page.locator(".daily-rate-card").count(),1);
  await page.locator("#priceSearch").fill("");
  await page.locator("#wholesaleTab").click();
  assert.equal(await page.locator("#wholesaleTab").getAttribute("aria-pressed"),"true");
  await page.locator("#retailTab").click();
  await page.locator("#copyBasket:not([disabled])").waitFor({timeout:15000});
  await page.locator("#basketBudget").fill("1500");
  await page.locator("#basketBudgetStatus").getByText(/below your budget/).waitFor();
  await page.locator("#copyBasket").click();
  await page.locator("#basketShareStatus").getByText(/Summary copied/).waitFor();
  assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/Reported subtotal/);
  await page.evaluate(()=>{window.print=()=>{window.__printed=true}});
  await page.locator("#printBasket").click();
  assert.equal(await page.evaluate(()=>window.__printed),true);
  await page.locator(".rate-ask-button").first().click();
  await page.locator("#priceAiDialog").waitFor({state:"visible"});
  await page.locator("#priceAiInput").fill("Explain the selected price");
  await page.locator("#priceAiSend").click();
  await page.getByRole("button",{name:"Helpful",exact:true}).click();
  await page.getByText("Feedback received. Thank you.").waitFor();
  await page.keyboard.press("Escape");
  for(const width of [1280,375]) {
    await page.setViewportSize({width,height:900});
    for(const mode of ["light","dark","auto"]){
      await page.locator("#themeMode").selectOption(mode);
      if(mode!=="auto") assert.equal(await page.locator("html").getAttribute("data-theme"),mode);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),"horizontal overflow "+width+" "+mode);
    }
  }
  await page.goto(base+"/research.html");
  await page.getByRole("heading",{name:"How do wholesale prices reach households?"}).waitFor();
  assert.equal(await page.getByText("24,999",{exact:true}).count(),1);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2), "Research page overflows mobile");
  await page.goto(base+"/trust.html");
  await page.locator("#sourceRows").getByText("Within source cadence").waitFor();
  await page.goto(base);
  await page.evaluate(()=>navigator.serviceWorker.ready);
  await page.waitForFunction(()=>!!navigator.serviceWorker.controller);
  const manifest = await page.evaluate(async()=>fetch("/site.webmanifest").then(r=>r.json()));
  assert.equal(manifest.display,"standalone");
  for(const size of [192,512]){
    const icon=manifest.icons.find(x=>x.sizes===size+"x"+size);
    assert.ok(icon);
    const dimensions=await page.evaluate(src=>new Promise((resolve,reject)=>{const img=new Image();img.onload=()=>resolve([img.naturalWidth,img.naturalHeight]);img.onerror=reject;img.src=src;}),icon.src);
    assert.deepEqual(dimensions,[size,size]);
  }
  const cached=await page.evaluate(async()=>{const c=await caches.open("daily-basket-offline-v1");return (await c.keys()).map(x=>new URL(x.url).pathname)});
  assert.deepEqual(cached,["/offline.html"]);
  await context.setOffline(true);
  await page.locator("#offlineNotice").waitFor({state:"visible"});
  await page.reload();
  await page.getByRole("heading",{name:"You're offline"}).waitFor();
  assert.equal(await page.locator("#priceCards").count(),0);
  await context.setOffline(false);
  await page.getByRole("link",{name:"Try again"}).click();
  await page.locator("#priceCards").getByText("Onion",{exact:true}).waitFor({timeout:25000});
  assert.equal(pageErrors.length,0,pageErrors.join("\n"));
  await context.close();
  console.log("Browser smoke passed: search, tabs, basket budget/copy/print, dialog, desktop/mobile light/dark/auto, source status, keyboard, reduced motion, install manifest and offline recovery.");
} finally {await browser.close();await new Promise(resolve=>server.close(resolve));}
