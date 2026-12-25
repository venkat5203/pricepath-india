const message = document.getElementById("statusMessage");
const rows = document.getElementById("sourceRows");
const button = document.getElementById("refreshStatus");
const statuses = {current:"Within source cadence",stale:"Stale",historical_archive:"Historical archive",unknown:"Unknown"};
async function refresh() {
  button.disabled=true; rows.replaceChildren(); message.textContent="Checking published coverage…";
  try {
    const config=await fetch("/api/config",{cache:"no-store"});
    if(!config.ok) throw new Error("Configuration unavailable");
    const {apiBaseUrl}=await config.json();
    if(!apiBaseUrl) throw new Error("Missing API");
    const response=await fetch(apiBaseUrl.replace(/\/$/,"")+"/sources/status",{cache:"no-store"});
    if(!response.ok) throw new Error("Source status unavailable");
    const data=await response.json();
    for(const item of data.series || []) {
      const tr=document.createElement("tr");
      for(const [i,value] of [[0,item.source+" / "+item.market_level+" ("+item.kind+")"],[1,item.latest_observed_date],[2,item.last_retrieved_at],[3,statuses[item.status]||"Unknown"]]) {
        const td=document.createElement("td"); td.textContent=String(value??"Not reported");
        if(i===3) td.className="status "+(statuses[item.status]?item.status:"unknown");
        tr.append(td);
      }
      rows.append(tr);
    }
    message.textContent=data.series?.length ? data.note : "No observed source records are available.";
  } catch (_) { message.textContent="Source status is temporarily unavailable. Check the named publisher links below."; }
  finally {button.disabled=false;}
}
button.addEventListener("click",refresh);refresh();