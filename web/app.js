const state = {
  api: "",
  source: "observed",
  commodity: "",
  unit: "",
  rows: [],
  filters: { commodities: [], geographies: [] },
  activeSync: null,
  researchLoaded: false,
  briefing: null,
  marketView: "retail",
  marketSearch: "",
  dailyHistory: [],
  assistantItems: {},
  nonvegData: null,
  vegetableSearch: "",
  produceImageManifest: {},
  nonvegCity: "Hyderabad",
  assistantItem: null,
  assistantHistory: [],
  assistantBusy: false,
  aiAuthReady: false,
  basketItems: [],
  basketResult: null,
  basketBusy: false,
  basketInitialized: false,
  basketHasSavedList: false,
};

const DEFAULT_BASKET_ITEMS = [
  { commodity: "Rice", quantity: 5 },
  { commodity: "Atta (Wheat)", quantity: 2 },
  { commodity: "Tur/Arhar Dal", quantity: 1 },
  { commodity: "Onion", quantity: 1 },
  { commodity: "Potato", quantity: 2 },
  { commodity: "Tomato", quantity: 1 },
  { commodity: "Eggs", quantity: 1 },
];
const BASKET_STORAGE_KEY = "rateora_household_basket_v1";
const BASKET_ALLOWED_UNITS = new Set(["kg", "litre", "dozen"]);
try {
  const savedBasket = JSON.parse(localStorage.getItem(BASKET_STORAGE_KEY) || "null");
  if (Array.isArray(savedBasket)) {
    state.basketHasSavedList = true;
    state.basketItems = savedBasket
      .filter((item) => item && typeof item.commodity === "string")
      .map((item) => ({ commodity: item.commodity, quantity: Number(item.quantity) > 0 ? Number(item.quantity) : 1 }));
  }
} catch (_error) {
  state.basketHasSavedList = false;
}

const $ = (id) => document.getElementById(id);
const number = (value) => Number(value || 0).toLocaleString("en-IN");
const money = (value) => "₹" + Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const sourceNames = {
  DOCA_PRICE_MONITORING: "Department of Consumer Affairs",
  CEDA_AGMARKNET: "AGMARKNET · CEDA archive",
  CEDA_AGMARKNET_V1: "CEDA Data Portal · AGMARKNET",
  CEDA_AGMARKNET_V1_PRICES: "CEDA Data Portal · district prices",
  CEDA_AGMARKNET_V1_ARRIVALS: "CEDA Data Portal · arrivals",
  CEDA_AGMARKNET_PRICES: "AGMARKNET · CEDA prices",
  CEDA_AGMARKNET_ARRIVALS: "AGMARKNET · CEDA arrivals",
  DOCA_RETAIL: "DoCA retail report",
  DOCA_WHOLESALE: "DoCA wholesale report",
};
const seriesColors = ["#bd6248", "#497a5b", "#c19138", "#7b627b", "#648b8d", "#88715c"];

async function request(path, options = {}) {
  if (!state.api) throw new Error("RATEORA is not connected. Configure PRICEPATH_API_BASE_URL in Vercel.");
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
  const response = await fetch(state.api + path, { ...options, headers });
  if (!response.ok) {
    const body = await response.text();
    throw new Error("API " + response.status + " — " + body.slice(0, 220));
  }
  return response.json();
}

function notice(message, kind = "info") {
  $("notice").hidden = false;
  $("notice").className = "notice " + kind;
  $("notice").textContent = message;
}
function clearNotice() {
  $("notice").hidden = true;
  $("notice").textContent = "";
}
function apiState(message, kind) {
  $("apiState").innerHTML = "<i></i>" + escapeHtml(message);
  $("apiState").className = "status-pill " + kind;
}
function friendlySource(source) {
  return sourceNames[source] || String(source || "Public source").replaceAll("_", " ");
}
function unitLabel(unit) {
  if (unit === "source_price_unit") return "source unit (not converted)";
  if (!unit) return "source unit not supplied";
  return String(unit);
}
function priceTypeLabel(value) {
  return ({ retail: "Retail", wholesale: "Wholesale", mandi_modal: "Mandi modal" })[value]
    || String(value || "Price").replaceAll("_", " ");
}
function prettyLevel(level) {
  return ({
    national_average: "National average",
    state_aggregate: "State aggregate",
    district_aggregate: "District aggregate",
    mandi_market: "Mandi / market",
  })[level] || String(level || "Reported level").replaceAll("_", " ");
}
function friendlyStatus(status) {
  return ({
    queued: "Waiting to start",
    running: "Checking source",
    success: "Updated",
    success_empty: "No new rows",
    failed: "Could not update",
    complete: "All checks complete",
    complete_with_errors: "Finished with source issues",
  })[status] || String(status || "Unknown").replaceAll("_", " ");
}
function dateLabel(value) {
  if (!value) return "Not reported";
  const raw = String(value).slice(0, 10);
  const date = new Date(raw + "T00:00:00");
  return Number.isNaN(date.getTime()) ? raw : date.toLocaleDateString("en-IN", {
    day: "2-digit", month: "short", year: "numeric",
  });
}
function timestampLabel(value) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString("en-IN", {
    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
  });
}

async function config() {
  const response = await fetch("/api/config", { cache: "no-store" });
  const settings = response.ok ? await response.json() : {};
  state.api = String(settings.apiBaseUrl || "").replace(/\/$/, "");
  state.aiAuthReady = Boolean(settings.aiAuthReady);
  if (!state.api) throw new Error("Set PRICEPATH_API_BASE_URL in Vercel to connect the live data service.");
}

function metrics(health, stats, alerts) {
  $("mObservations").textContent = number(stats.observed_observations);
  $("mArrivals").textContent = number(stats.observed_market_arrivals);
  $("mAlerts").textContent = number(alerts.filter((item) => item.status === "open" && !item.is_simulated).length);
  $("mQuality").textContent = number(stats.unresolved_quality_issues);
  const cedaMode = health.ceda_api_mode === "current_data_portal"
    ? "CEDA Data Portal" : "legacy CEDA fallback";
  $("asOf").textContent = "Checked " + new Date().toLocaleTimeString("en-IN", {
    hour: "2-digit", minute: "2-digit",
  }) + " · " + health.database.toUpperCase() + " · " + cedaMode;
}

function lineColor(priceType, index) {
  if (priceType === "retail") return "#bd6248";
  if (priceType === "wholesale") return "#497a5b";
  if (priceType === "mandi_modal") return "#c19138";
  return seriesColors[index % seriesColors.length];
}

function draw(rows) {
  const canvas = $("priceChart");
  const context = canvas.getContext("2d");
  const bounds = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  const width = Math.max(320, Math.floor(bounds.width));
  const height = 310;
  canvas.width = Math.floor(width * ratio);
  canvas.height = Math.floor(height * ratio);
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);

  const grouped = new Map();
  rows.forEach((row) => {
    const key = [priceTypeLabel(row.price_type), row.geography, friendlySource(row.source)].join(" · ");
    if (!grouped.has(key)) grouped.set(key, []);
    grouped.get(key).push(row);
  });
  const series = [...grouped.entries()].slice(0, 8).map(([name, values], index) => ({
    name,
    priceType: values[0].price_type,
    values: values.sort((a, b) => a.observed_date.localeCompare(b.observed_date)),
    color: lineColor(values[0].price_type, index),
    dash: values[0].price_type === "mandi_modal" ? [5, 3] : [],
  }));
  const padding = { left: 58, right: 20, top: 22, bottom: 40 };

  if (!series.length) {
    context.fillStyle = "#746f64";
    context.font = "14px system-ui";
    context.fillText("No observations are available for this selection.", padding.left, 90);
    $("legend").innerHTML = "";
    $("chartCount").textContent = "0 observations";
    $("chartMeta").textContent = "No source series available";
    return;
  }

  const values = rows.map((row) => Number(row.price_value)).filter(Number.isFinite);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || Math.max(1, max * 0.1);
  const dates = rows.map((row) => row.observed_date).sort();
  const first = dates[0];
  const last = dates[dates.length - 1];
  const firstTime = new Date(first).getTime();
  const lastTime = new Date(last).getTime();
  const x = (date) => padding.left + (
    (new Date(date).getTime() - firstTime) / (lastTime - firstTime || 1)
  ) * (width - padding.left - padding.right);
  const y = (value) => height - padding.bottom - (
    (Number(value) - min) / span
  ) * (height - padding.top - padding.bottom);

  context.strokeStyle = "#e6dfd1";
  context.lineWidth = 1;
  context.fillStyle = "#777267";
  context.font = "11px system-ui";
  context.textAlign = "right";
  for (let step = 0; step <= 4; step += 1) {
    const value = min + span * step / 4;
    const yPosition = y(value);
    context.beginPath();
    context.moveTo(padding.left, yPosition);
    context.lineTo(width - padding.right, yPosition);
    context.stroke();
    context.fillText(value.toFixed(1), padding.left - 9, yPosition + 4);
  }

  series.forEach((item) => {
    context.strokeStyle = item.color;
    context.lineWidth = item.priceType === "mandi_modal" ? 1.8 : 2.5;
    context.setLineDash(item.dash);
    context.lineCap = "round";
    context.lineJoin = "round";
    context.beginPath();
    item.values.forEach((row, index) => {
      const px = x(row.observed_date);
      const py = y(row.price_value);
      if (index === 0) context.moveTo(px, py);
      else context.lineTo(px, py);
    });
    context.stroke();
    context.setLineDash([]);
    const tail = item.values[item.values.length - 1];
    context.fillStyle = item.color;
    context.beginPath();
    context.arc(x(tail.observed_date), y(tail.price_value), 3.5, 0, Math.PI * 2);
    context.fill();
  });

  context.fillStyle = "#777267";
  context.textAlign = "left";
  context.fillText(dateLabel(first), padding.left, height - 13);
  context.textAlign = "right";
  context.fillText(dateLabel(last), width - padding.right, height - 13);

  $("legend").innerHTML = series.map((item) => (
    '<span><i style="background:' + item.color + '"></i>' + escapeHtml(item.name) + "</span>"
  )).join("");
  $("chartCount").textContent = number(rows.length) + " records · " + series.length + " separate series";
  $("chartMeta").textContent = dateLabel(first) + " to " + dateLabel(last) + " · one line per source and geography";
}

function renderRows(rows) {
  $("researchPriceRows").innerHTML = rows.slice(0, 30).map((row) => {
    const mode = row.is_simulated ? "SIMULATED" : "OBSERVED";
    return "<tr>"
      + "<td>" + escapeHtml(dateLabel(row.observed_date)) + "</td>"
      + "<td><b>" + escapeHtml(row.commodity) + "</b></td>"
      + "<td>" + escapeHtml(row.geography) + "</td>"
      + "<td>" + escapeHtml(prettyLevel(row.market_level)) + "</td>"
      + "<td>" + money(row.price_value) + " / " + escapeHtml(unitLabel(row.base_unit)) + "</td>"
      + "<td>" + escapeHtml(friendlySource(row.source)) + "</td>"
      + '<td><span class="tag ' + (row.is_simulated ? "simulated" : "observed") + '">' + mode + "</span></td>"
      + "</tr>";
  }).join("") || '<tr><td colspan="7" class="empty">No observations match these filters.</td></tr>';
}

function updateUnitOptions(rows) {
  const counts = new Map();
  rows.forEach((row) => counts.set(row.base_unit, (counts.get(row.base_unit) || 0) + 1));
  const units = [...counts.keys()].sort((a, b) => String(a).localeCompare(String(b)));
  const select = $("unitSelect");
  const previous = state.unit;
  select.innerHTML = units.map((unit) => (
    '<option value="' + escapeHtml(unit) + '">' + escapeHtml(unitLabel(unit)) + "</option>"
  )).join("") || '<option value="">No units</option>';
  state.unit = units.includes(previous)
    ? previous
    : (units.sort((a, b) => (counts.get(b) - counts.get(a)))[0] || "");
  select.value = state.unit;
}

async function explorer() {
  const query = new URLSearchParams({
    source: state.source,
    commodity: state.commodity,
    limit: "12000",
  });
  state.rows = await request("/prices?" + query.toString()) || [];
  updateUnitOptions(state.rows);
  const unitRows = state.rows.filter((row) => row.base_unit === state.unit);
  const ordered = [...unitRows].sort((a, b) => a.observed_date.localeCompare(b.observed_date));
  draw(ordered.slice(-1200));
  renderRows([...state.rows].sort((a, b) => b.observed_date.localeCompare(a.observed_date)));
  $("chartTitle").textContent = (state.commodity || "Selected commodity") + " price movement";
  $("chartMeta").textContent = "Chart unit: " + unitLabel(state.unit);
  const mandi = unitRows.some((row) => row.price_type === "mandi_modal");
  const unverified = unitRows.some((row) => row.base_unit === "source_price_unit");
  $("chartContext").innerHTML = "<b>How to read this chart</b><span>"
    + (unverified
      ? "These CEDA modal prices are shown in the provider's returned values. The API response does not specify the unit, so RATEORA does not convert or combine them with ₹/kg series."
      : mandi
        ? "The green wholesale, terracotta retail and ochre mandi lines describe different points in the chain. Mandi observations are upstream market prices; they are not the same shops or dates as national retail snapshots."
        : "Each line is a separate source and geography. A gap means that source did not report an observation for that date; RATEORA does not interpolate or fill missing days.")
    + "</span>";
}

function spreads(rows) {
  $("spreadList").innerHTML = rows.length ? rows.map((row) => (
    '<div class="spread-row"><div><div class="row-title">' + escapeHtml(row.commodity)
    + " · " + escapeHtml(row.geography) + '</div><div class="row-sub">Retail '
    + money(row.retail) + " · wholesale " + money(row.wholesale) + " / "
    + escapeHtml(row.base_unit) + " · " + escapeHtml(dateLabel(row.observed_date))
    + '</div></div><div class="row-value ' + (row.retail_wholesale_gap >= 0 ? "warm" : "cool") + '">'
    + money(row.retail_wholesale_gap) + '<div class="row-sub">'
    + Number(row.gap_pct_of_wholesale || 0).toFixed(1) + "% of wholesale</div></div></div>"
  )).join("") : '<div class="empty">No exact-date retail/wholesale pairs are available. The dashboard will not create matches across different sources or markets.</div>';
}

function matchability(report) {
  const rows = report.matched_series || [];
  $("matchability").innerHTML = rows.length ? rows.slice(0, 10).map((row) => (
    '<div class="match-row"><div><div class="row-title">' + escapeHtml(row.commodity)
    + " · " + escapeHtml(row.geography) + '</div><div class="row-sub">'
    + escapeHtml(row.source) + " · " + escapeHtml(row.base_unit)
    + '</div></div><div class="row-value">'
    + number(row.matched_dates) + '<div class="row-sub">'
    + (row.sufficient_for_exploratory_model ? "minimum met" : "below 30-pair threshold")
    + "</div></div></div>"
  )).join("") : '<div class="empty">No exact-date matched series yet. Exploratory modelling stays disabled until at least 30 valid pairs exist.</div>';
}

function freshnessClass(age) {
  if (age == null) return "age-unknown";
  if (age <= 7) return "age-fresh";
  if (age <= 45) return "age-aging";
  return "age-stale";
}

function renderCoverageRow(row, arrival = false) {
  const age = row.observation_age_days;
  const ageText = age == null ? "age not available" : (age === 0 ? "reported today" : age + " days since observation");
  const label = friendlySource(row.source);
  const detail = arrival ? "Market arrivals · " + (row.source_unit || "source unit") : prettyLevel(row.market_level);
  const observed = dateLabel(row.latest_observed_date);
  const retrieved = timestampLabel(row.last_retrieved_at);
  return '<div class="coverage-row"><div class="coverage-main"><div class="row-title">'
    + escapeHtml(label) + '</div><div class="row-sub">' + escapeHtml(detail)
    + " · " + number(row.commodities) + " commodities · " + number(row.geographies) + " geographies"
    + '</div><div class="row-sub">Observation <b>' + escapeHtml(observed)
    + '</b> · fetched ' + escapeHtml(retrieved) + '</div></div><div class="coverage-side">'
    + '<span class="age-pill ' + freshnessClass(age) + '">' + escapeHtml(ageText)
    + '</span><b>' + number(row.observations) + '</b><small>records</small></div></div>';
}

function coverage(report) {
  const prices = (report.price_series || []).map((row) => renderCoverageRow(row, false));
  const arrivals = (report.arrival_series || []).map((row) => renderCoverageRow(row, true));
  const markup = [...prices, ...arrivals].join("");
  $("coverageList").innerHTML = markup || '<div class="empty">No source data has been ingested yet.</div>';
}

function runs(rows) {
  $("runList").innerHTML = rows.length ? rows.slice(0, 8).map((row) => {
    let details = {};
    try { details = JSON.parse(row.details_json || "{}"); } catch { details = {}; }
    const status = row.status || "unknown";
    const statusClass = status === "failed" ? "failed" : status === "running" ? "running" : "complete";
    const observationRange = details.first_observed_date && details.last_observed_date
      ? dateLabel(details.first_observed_date) + " — " + dateLabel(details.last_observed_date)
      : "Observation dates not returned";
    return '<div class="run-row"><div class="run-main"><div class="row-title">'
      + escapeHtml(friendlySource(row.source)) + '</div><div class="row-sub">'
      + escapeHtml(timestampLabel(row.started_at)) + " · " + escapeHtml(observationRange)
      + '</div>' + (row.error_message ? '<div class="row-sub error-text">'
      + escapeHtml(row.error_message) + "</div>" : "") + '</div><div class="run-result">'
      + '<b>' + number(row.records_saved) + '</b><span class="run-status ' + statusClass
      + '">' + escapeHtml(friendlyStatus(status)) + "</span></div></div>";
  }).join("") : '<div class="empty">No source checks have been recorded yet.</div>';
}

function renderSyncProgress(progress) {
  $("syncPanel").hidden = false;
  const sources = progress.sources || [];
  const completed = Number(progress.completed_sources || 0);
  const total = Number(progress.total_sources || progress.expected_sources?.length || 4);
  $("syncCount").textContent = completed + " of " + total + " complete";
  $("syncBar").style.width = Math.max(0, Math.min(100, Number(progress.progress_percent || 0))) + "%";
  const done = progress.status === "complete" || progress.status === "complete_with_errors";
  $("syncHeading").textContent = done
    ? (progress.status === "complete" ? "Source check finished" : "Source check finished with issues")
    : "Checking each publisher";
  $("syncSummary").textContent = done
    ? "The source checks are complete. Review the result of each publisher below; a failed source does not invalidate the others."
    : "The dashboard remains available. Each publisher is checked independently and its result appears here as soon as it finishes.";

  const expected = progress.expected_sources || ["DOCA_RETAIL", "DOCA_WHOLESALE", "CEDA_AGMARKNET_PRICES", "CEDA_AGMARKNET_ARRIVALS"];
  const bySource = new Map(sources.map((item) => [item.source, item]));
  $("syncSources").innerHTML = expected.map((name) => {
    const item = bySource.get(name);
    const status = item?.status || "queued";
    const detail = !item ? "Waiting for its turn"
      : status === "running" ? "Request sent · waiting for the publisher"
      : status === "failed" ? (item.error_message || item.error || "Publisher did not return data")
      : status === "success_empty" ? (item.message || "No new parseable rows returned")
      : number(item.records_saved) + " rows saved · observations " + dateLabel(item.last_observed_date);
    const rowCount = item && status === "success" ? number(item.records_saved) + " saved" : friendlyStatus(status);
    const klass = status === "failed" ? "failed" : status === "running" ? "running" : status === "queued" ? "queued" : "success";
    return '<article class="sync-source ' + klass + '"><div class="sync-source-top"><b>'
      + escapeHtml(friendlySource(name)) + '</b><span class="run-status ' + klass + '">'
      + escapeHtml(rowCount) + '</span></div><p>' + escapeHtml(detail) + "</p></article>";
  }).join("");
}

const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

async function monitorSync(syncId) {
  state.activeSync = syncId;
  for (let attempt = 0; attempt < 360; attempt += 1) {
    try {
      const progress = await request("/sync/status/" + encodeURIComponent(syncId));
      renderSyncProgress(progress);
      if (progress.status === "complete" || progress.status === "complete_with_errors") {
        state.activeSync = null;
        $("syncBtn").disabled = false;
        $("syncBtn").innerHTML = '<span class="button-icon">↻</span> Check public sources';
        await refresh();
        const failed = (progress.sources || []).filter((item) => item.status === "failed").length;
        notice(
          failed ? failed + " source check(s) failed. Successful feeds remain available; open Sources & quality to inspect the details."
            : "All connected public sources finished checking. Their actual observation dates are shown below.",
          failed ? "warning" : "success"
        );
        return;
      }
    } catch (error) {
      $("syncSummary").textContent = "The status check could not be reached: " + error.message;
    }
    await wait(2500);
  }
  state.activeSync = null;
  $("syncBtn").disabled = false;
  $("syncBtn").innerHTML = '<span class="button-icon">↻</span> Check public sources';
  notice("The source check is taking longer than expected. Open Recent source activity for the latest saved result.", "warning");
}

async function sync() {
  const button = $("syncBtn");
  if (state.activeSync) return;
  button.disabled = true;
  button.textContent = "Starting checks…";
  clearNotice();
  try {
    const response = await fetch("/api/sync", { method: "POST" });
    const body = await response.json();
    if (!response.ok) {
      if (response.status === 409) {
        throw new Error("Another source check is already running. Its latest results are shown under Recent source activity.");
      }
      throw new Error(body.detail || body.error || "The source check could not be started.");
    }
    state.activeSync = body.sync_id;
    renderSyncProgress({
      status: "queued",
      completed_sources: 0,
      total_sources: (body.expected_sources || []).length,
      progress_percent: 0,
      expected_sources: body.expected_sources,
      sources: [],
    });
    button.textContent = "Checking sources…";
    await monitorSync(body.sync_id);
  } catch (error) {
    button.disabled = false;
    button.innerHTML = '<span class="button-icon">↻</span> Check public sources';
    notice(error.message, "warning");
  }
}

async function refresh() {
  clearNotice();
  apiState("Reading source records", "pending");
  try {
    const [health, stats, alerts, filters, spreadRows, matchReport, coverageReport, runRows] = await Promise.all([
      request("/health"),
      request("/metrics"),
      request("/alerts?limit=100"),
      request("/filters"),
      request("/analytics/spreads?source=observed"),
      request("/analytics/matchability"),
      request("/analytics/coverage"),
      request("/sources/runs?limit=20"),
    ]);
    state.filters = filters;
    metrics(health, stats, alerts);
    state.researchLoaded = true;
    spreads(spreadRows);
    matchability(matchReport);
    coverage(coverageReport);
    runs(runRows);
    if (!$("commoditySelect").dataset.loaded) {
      const commodities = filters.commodities || [];
      $("commoditySelect").innerHTML = commodities.map((commodity) => (
        '<option value="' + escapeHtml(commodity) + '">' + escapeHtml(commodity) + "</option>"
      )).join("") || '<option value="">No commodities</option>';
      $("commoditySelect").dataset.loaded = "1";
      state.commodity = commodities.includes("Onion") ? "Onion" : (commodities[0] || "");
      $("commoditySelect").value = state.commodity;
    }
    await explorer();
    apiState("Data service online", "ok");
  } catch (error) {
    apiState("Data service unavailable", "error");
    notice(error.message, "warning");
  }
}

$("syncBtn").addEventListener("click", sync);
$("commoditySelect").addEventListener("change", async (event) => {
  state.commodity = event.target.value;
  try { await explorer(); } catch (error) { notice(error.message, "warning"); }
});
$("sourceMode").addEventListener("change", async (event) => {
  state.source = event.target.value;
  try { await explorer(); } catch (error) { notice(error.message, "warning"); }
});
$("unitSelect").addEventListener("change", async (event) => {
  state.unit = event.target.value;
  try { await explorer(); } catch (error) { notice(error.message, "warning"); }
});
window.addEventListener("resize", () => {
  if (state.rows.length) {
    const unitRows = state.rows.filter((row) => row.base_unit === state.unit);
    draw(unitRows.slice(-1200));
  }
});

async function buildClientBriefingFallback() {
  const records = await request("/prices?source=observed&limit=20000");
  if (!records.length) throw new Error("No observed prices are available.");

  const timeOf = (value) => Date.parse(String(value).slice(0, 10) + "T00:00:00Z");
  const asOf = records.reduce((latest, row) => Math.max(latest, timeOf(row.observed_date)), 0);
  const cutoff = asOf - 2 * 86400000;
  const groups = new Map();
  records.forEach((row) => {
    const key = [row.commodity, row.geography, row.price_type, row.base_unit, row.source, row.market_level].join("|");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  });

  const current = [];
  groups.forEach((rows) => {
    rows.sort((a, b) => timeOf(a.observed_date) - timeOf(b.observed_date) || Number(a.id) - Number(b.id));
    const latest = rows[rows.length - 1];
    const latestTime = timeOf(latest.observed_date);
    if (latestTime < cutoff) return;
    const item = {
      commodity: latest.commodity,
      geography: latest.geography,
      price_type: latest.price_type,
      base_unit: latest.base_unit,
      market_level: latest.market_level,
      source: latest.source,
      latest_date: latest.observed_date,
      latest_price: Number(latest.price_value),
      retrieved_at: latest.retrieved_at || "",
      previous_date: null,
      previous_price: null,
      change_value: null,
      change_pct: null,
      comparison_days: null,
      wholesale_comparison: null,
      explanation: "",
    };
    const previous = rows.slice(0, -1).reverse().find((row) => timeOf(row.observed_date) < latestTime);
    if (previous) {
      const gap = Math.round((latestTime - timeOf(previous.observed_date)) / 86400000);
      if (gap >= 5 && gap <= 9) {
        const oldPrice = Number(previous.price_value);
        const change = item.latest_price - oldPrice;
        item.previous_date = previous.observed_date;
        item.previous_price = oldPrice;
        item.change_value = change;
        item.change_pct = oldPrice ? change / oldPrice * 100 : null;
        item.comparison_days = gap;
      }
    }
    current.push(item);
  });

  const wholesale = current.filter((item) => item.price_type === "wholesale" && item.previous_date);
  const retail = current.filter((item) => item.price_type === "retail");
  retail.forEach((item) => {
    const peer = wholesale.find((candidate) =>
      candidate.commodity === item.commodity
      && candidate.geography === item.geography
      && candidate.base_unit === item.base_unit
      && candidate.source === item.source
      && candidate.previous_date === item.previous_date
      && candidate.latest_date === item.latest_date
    );
    if (peer) {
      item.wholesale_comparison = {
        previous_price: peer.previous_price,
        latest_price: peer.latest_price,
        change_pct: peer.change_pct,
        previous_date: peer.previous_date,
        latest_date: peer.latest_date,
      };
    }
    if (item.change_pct == null) {
      item.explanation = "There is no matching report from about a week earlier, so a seven-day change cannot be calculated yet.";
    } else if (!item.wholesale_comparison) {
      const word = item.change_pct > 0 ? "rose" : item.change_pct < 0 ? "fell" : "was almost unchanged";
      item.explanation = "The reported retail price " + word + " by " + Math.abs(item.change_pct).toFixed(1)
        + "%. There is no matching wholesale report for the same dates, so the reason cannot be confirmed from these reports.";
    } else {
      const peerChange = Number(item.wholesale_comparison.change_pct || 0);
      if (item.change_pct * peerChange > 0) {
        item.explanation = "The matching wholesale price moved in the same direction ("
          + formatPercent(peerChange) + "). That suggests the change is also visible earlier in the supply chain, but it does not prove the exact cause.";
      } else {
        item.explanation = "The retail price moved while the matching wholesale price moved the other way ("
          + formatPercent(peerChange) + "). The available reports do not show a clear shared upstream reason.";
      }
    }
  });

  const compare = retail.filter((item) => item.change_pct != null);
  const increased = compare.filter((item) => item.change_pct > 0.05);
  const decreased = compare.filter((item) => item.change_pct < -0.05);
  const flat = compare.filter((item) => Math.abs(item.change_pct) <= 0.05);
  const wholesaleRows = current.filter((item) => item.price_type === "wholesale");
  const up = increased.slice().sort((a, b) => b.change_pct - a.change_pct).slice(0, 5);
  const down = decreased.slice().sort((a, b) => a.change_pct - b.change_pct).slice(0, 5);
  const periodStart = compare.length ? compare.map((item) => item.previous_date).sort()[0] : null;
  const periodEnd = compare.length ? compare.map((item) => item.latest_date).sort().slice(-1)[0] : new Date(asOf).toISOString().slice(0, 10);
  const sourceLatest = new Map();
  records.forEach((row) => {
    const date = String(row.observed_date).slice(0, 10);
    if (!sourceLatest.has(row.source) || date > sourceLatest.get(row.source)) sourceLatest.set(row.source, date);
  });
  const stale = Array.from(sourceLatest, ([source, latest]) => ({
    source,
    latest_observed_date: latest,
    age_days: Math.round((asOf - timeOf(latest)) / 86400000),
  })).filter((item) => item.age_days > 30);

  const movementSize = (item) => item.change_pct == null ? -1 : Math.abs(item.change_pct);
  retail.sort((a, b) => movementSize(b) - movementSize(a));
  wholesaleRows.sort((a, b) => movementSize(b) - movementSize(a));
  return {
    status: "ok",
    window_days: 7,
    period_start: periodStart,
    period_end: periodEnd,
    as_of_date: new Date(asOf).toISOString().slice(0, 10),
    generated_at: new Date().toISOString(),
    summary: {
      items_tracked: retail.length,
      items_compared: compare.length,
      increased: increased.length,
      decreased: decreased.length,
      little_changed: flat.length,
      no_comparison: retail.length - compare.length,
    },
    story: "Across " + compare.length + " comparable food items, " + increased.length
      + " became costlier, " + decreased.length + " became cheaper and " + flat.length
      + " changed very little. Matching wholesale movements can be useful clues, but these reports do not prove the exact cause.",
    ai_mode: "deterministic_fallback",
    ai_available: false,
    ai_fallback_reason: "The AI model is not configured; this report uses deterministic, evidence-checked commentary.",
    retail_prices: retail,
    wholesale_prices: wholesaleRows,
    top_increases: up,
    top_decreases: down,
    stale_sources: stale,
    data_note: "The nearest available earlier report is used for a seven-day comparison. Missing reports are not treated as zero change.",
  };
}

let lastBriefingLoadAt = 0;
let briefingRefreshInProgress = false;

async function refreshWeeklyBriefing() {
  if (briefingRefreshInProgress) return;
  briefingRefreshInProgress = true;
  try {
    const health = await request("/health");
    let briefing;
    try { briefing = await request("/analytics/weekly-briefing?window_days=7"); }
    catch (briefingError) { briefing = await buildClientBriefingFallback(); }
    state.briefing = briefing;
    renderDailyRates();
    state.dailyHistory = await request("/prices?source=observed&limit=20000").catch(() => []);
    renderDailyRates();
    refreshHouseholdBasketCatalog();
    lastBriefingLoadAt = Date.now();
    $("briefNotice").hidden = true;
    $("briefNotice").textContent = "";
    if (health && health.status === "ok") $("briefUpdated").title = "Connected to the public price database. Report dates are supplied by publishers.";
  } catch (error) {
    if (!state.briefing) {
      $("briefNotice").hidden = false;
      $("briefNotice").textContent = "RATEORA could not load the latest reported rates. Please refresh in a moment.";
      $("briefNotice").className = "daily-notice warning";
    }
  } finally { briefingRefreshInProgress = false; }
}

(async () => {
  try {
    await config();
    await refreshWeeklyBriefing();
  } catch (error) {
    $("briefNotice").hidden = false;
    $("briefNotice").textContent = "RATEORA could not connect to its market data service.";
    $("briefNotice").className = "daily-notice warning";
  }
})();

const BRIEFING_REFRESH_INTERVAL_MS = 6 * 60 * 60 * 1000;
window.setInterval(() => { if (!document.hidden) refreshWeeklyBriefing(); }, BRIEFING_REFRESH_INTERVAL_MS);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && Date.now() - lastBriefingLoadAt >= BRIEFING_REFRESH_INTERVAL_MS) refreshWeeklyBriefing();
});

$("researchView").addEventListener("toggle", () => {
  if ($("researchView").open && !state.researchLoaded) {
    refresh();
  }
});

function formatPercent(value) {
  const numeric = Number(value || 0);
  const arrow = numeric > 0.05 ? "↑ " : numeric < -0.05 ? "↓ " : "";
  const sign = numeric > 0.05 ? "+" : "";
  return arrow + sign + numeric.toFixed(1) + "%";
}

function shortUnit(unit) {
  return ({ kg: "kg", litre: "L", dozen: "dozen", "source_price_unit": "source unit" })[unit]
    || String(unit || "unit");
}

function moveClass(value) {
  const numeric = Number(value || 0);
  return numeric > 0.05 ? "up" : numeric < -0.05 ? "down" : "flat";
}

function sparklineMarkup(item) {
  const history = state.dailyHistory.filter((row) =>
    row.commodity === item.commodity
    && row.geography === item.geography
    && row.price_type === item.price_type
    && row.base_unit === item.base_unit
    && row.source === item.source
    && row.market_level === item.market_level
  );
  const byDate = new Map();
  history.forEach((row) => byDate.set(String(row.observed_date).slice(0, 10), Number(row.price_value)));
  const points = [...byDate.entries()].sort((a, b) => a[0].localeCompare(b[0])).slice(-8).map((entry) => entry[1]).filter(Number.isFinite);
  if (points.length < 2) return '<div class="spark-empty">Loading recent trend…</div>';
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = max - min || Math.max(1, Math.abs(max) * 0.04);
  const coordinates = points.map((value, index) => ({ x: 3 + index * (106 / (points.length - 1)), y: 29 - ((value - min) / span) * 23 }));
  const path = coordinates.map((point, index) => (index ? "L" : "M") + point.x.toFixed(1) + "," + point.y.toFixed(1)).join(" ");
  const last = coordinates[coordinates.length - 1];
  const tone = item.change_pct == null ? "neutral" : moveClass(item.change_pct);
  return '<svg class="rate-sparkline ' + tone + '" viewBox="0 0 112 34" role="img" aria-label="Recent reported price trend"><path class="spark-path" d="' + path + '"></path><circle class="spark-end" cx="' + last.x.toFixed(1) + '" cy="' + last.y.toFixed(1) + '" r="2.8"></circle></svg>';
}

function slugify(value) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function renderDailyCard(item, index) {
  const unit = shortUnit(item.base_unit);
  const change = item.change_pct == null
    ? '<span class="rate-change unavailable">No comparison yet</span>'
    : '<span class="rate-change ' + moveClass(item.change_pct) + '">' + escapeHtml(formatPercent(item.change_pct)) + '</span>';
  const changeNote = item.change_pct == null ? "An earlier matching report is not available" : "Compared with " + dateLabel(item.previous_date);
  const previous = item.previous_price == null ? "Previous rate unavailable" : "Earlier rate " + money(item.previous_price) + " / " + unit;
  const askId = "food-" + String(index) + "-" + slugify(item.commodity) + "-" + slugify(item.price_type);
  state.assistantItems[askId] = { ...item, sourceKind: "produce", id: askId };
  return '<article class="daily-rate-card">'
    + '<div class="rate-card-top"><div class="rate-name-wrap">' + produceImageMarkup(item.commodity) + '<div class="rate-name"><b>' + escapeHtml(item.commodity) + '</b><small>' + escapeHtml(item.geography || "India") + ' · ' + escapeHtml(priceTypeLabel(item.price_type)) + '</small></div></div>' + change + '</div>'
    + '<div class="rate-card-middle"><div class="rate-current"><strong>' + money(item.latest_price) + '</strong><span>/ ' + escapeHtml(unit) + '</span></div><div class="rate-chart-wrap">' + sparklineMarkup(item) + '<small>Recent reports</small></div></div>'
    + '<div class="rate-card-foot"><span>Report ' + escapeHtml(dateLabel(item.latest_date)) + '</span><span>' + escapeHtml(changeNote) + '</span></div><div class="rate-card-previous">' + escapeHtml(previous) + '</div>'
    + '<div class="rate-card-actions"><button type="button" class="rate-ask-button" data-ask-id="' + escapeHtml(askId) + '"><span aria-hidden="true">✦</span> Ask about this price</button></div>'
    + '</article>';
}

function renderDailyRates() {
  const briefing = state.briefing;
  if (!briefing) return;
  const rows = state.marketView === "retail" ? (briefing.retail_prices || []) : (briefing.wholesale_prices || []);
  const query = state.marketSearch.trim().toLocaleLowerCase("en-IN");
  const filtered = rows.filter((item) => !query || String(item.commodity).toLocaleLowerCase("en-IN").includes(query))
    .sort((a, b) => String(a.commodity).localeCompare(String(b.commodity), "en-IN"));
  const latest = rows.reduce((max, item) => {
    const current = String(item.latest_date || "");
    return current > max ? current : max;
  }, briefing.as_of_date || "");
  $("dailyAsOf").textContent = dateLabel(latest);
  $("dailyCoverage").textContent = rows.length + " reported items · India national averages";
  $("briefUpdated").textContent = "Latest report " + dateLabel(latest);
  $("priceCount").textContent = filtered.length + (filtered.length === 1 ? " item" : " items");
  $("priceCards").innerHTML = filtered.length ? filtered.map(renderDailyCard).join("")
    : '<div class="daily-empty">No matching food item. Try another name, such as onion, rice or tomato.</div>';
}

$("retailTab").addEventListener("click", () => {
  state.marketView = "retail";
  $("retailTab").classList.add("active");
  $("wholesaleTab").classList.remove("active");
  $("retailTab").setAttribute("aria-pressed", "true");
  $("wholesaleTab").setAttribute("aria-pressed", "false");
  renderDailyRates();
});
$("wholesaleTab").addEventListener("click", () => {
  state.marketView = "wholesale";
  $("wholesaleTab").classList.add("active");
  $("retailTab").classList.remove("active");
  $("wholesaleTab").setAttribute("aria-pressed", "true");
  $("retailTab").setAttribute("aria-pressed", "false");
  renderDailyRates();
});
$("priceSearch").addEventListener("input", (event) => {
  state.marketSearch = event.target.value || "";
  renderDailyRates();
});


// --- Household basket: observed national retail prices only ---
function getHouseholdBasketCatalog() {
  const latestByCommodity = new Map();
  (state.dailyHistory || []).forEach((row) => {
    if (row.is_simulated || row.geography !== "India" || row.price_type !== "retail") return;
    if (row.source !== "DOCA_PRICE_MONITORING" || row.market_level !== "national_average") return;
    const unit = String(row.base_unit || "").toLowerCase();
    if (!BASKET_ALLOWED_UNITS.has(unit)) return;
    const value = Number(row.price_value);
    if (!Number.isFinite(value) || value <= 0) return;
    const key = String(row.commodity || "").trim();
    if (!key) return;
    const date = String(row.observed_date || "").slice(0, 10);
    const existing = latestByCommodity.get(key);
    if (!existing || date > existing.observed_date) {
      latestByCommodity.set(key, { ...row, commodity: key, observed_date: date, price_value: value, base_unit: unit });
    }
  });
  return [...latestByCommodity.values()].sort((a, b) => a.commodity.localeCompare(b.commodity, "en-IN"));
}

function basketUnit(unit) {
  return ({ kg: "kg", litre: "litre", dozen: "dozen" })[String(unit || "").toLowerCase()] || String(unit || "unit");
}

function basketQuantityStep(unit) {
  return unit === "dozen" ? "0.5" : "0.25";
}

function persistHouseholdBasket() {
  try {
    localStorage.setItem(BASKET_STORAGE_KEY, JSON.stringify(state.basketItems));
  } catch (_error) {
    // The basket still works for the current page session when storage is unavailable.
  }
}

function renderHouseholdBasket() {
  const catalog = getHouseholdBasketCatalog();
  const catalogByName = new Map(catalog.map((item) => [item.commodity, item]));
  const lineByName = new Map((state.basketResult?.line_items || []).map((item) => [item.commodity, item]));
  const selected = new Set(state.basketItems.map((item) => item.commodity));
  const availableToAdd = catalog.filter((item) => !selected.has(item.commodity));
  const select = $("basketItemSelect");
  if (select) {
    select.innerHTML = '<option value="">Choose a reported food item\u2026</option>' + availableToAdd
      .map((item) => '<option value="' + escapeHtml(item.commodity) + '">' + escapeHtml(item.commodity) + ' \u00b7 \u20b9' + number(item.price_value) + ' / ' + escapeHtml(basketUnit(item.base_unit)) + '</option>')
      .join("");
    select.disabled = availableToAdd.length === 0;
  }
  if ($("addBasketItem")) $("addBasketItem").disabled = !availableToAdd.length;
  if ($("calculateBasket")) $("calculateBasket").disabled = state.basketBusy || !state.basketItems.length;

  const lines = $("basketLines");
  if (!lines) return;
  if (!state.basketItems.length) {
    lines.innerHTML = '<div class="basket-empty">Your basket is empty. Add everyday items from the list above.</div>';
    renderHouseholdBasketSummary();
    return;
  }
  lines.innerHTML = state.basketItems.map((entry) => {
    const item = catalogByName.get(entry.commodity);
    const result = lineByName.get(entry.commodity);
    const unit = item ? basketUnit(item.base_unit) : (result ? basketUnit(result.base_unit) : "unit");
    const quantity = Number(entry.quantity || 1);
    const currentPrice = result ? Number(result.current_unit_price) : item ? Number(item.price_value) : null;
    const currentCost = result ? Number(result.current_cost) : Number.isFinite(currentPrice) ? currentPrice * quantity : null;
    const reportDate = result?.current_observation_date || item?.observed_date || "";
    let comparisonText = "Awaiting comparison";
    let comparisonTone = "neutral";
    if (result && result.difference != null) {
      const difference = Number(result.difference);
      comparisonText = (difference > 0 ? "+" : difference < 0 ? "\u2212" : "") + money(Math.abs(difference)) + " vs " + dateLabel(result.comparison_observation_date);
      comparisonTone = difference > 0.005 ? "up" : difference < -0.005 ? "down" : "flat";
    } else if (result) {
      comparisonText = "No close earlier match";
    }
    return '<article class="basket-line">'
      + '<div class="basket-product"><b>' + escapeHtml(entry.commodity) + '</b><small>'
      + (currentPrice == null ? 'No recent national retail price' : money(currentPrice) + ' / ' + escapeHtml(unit) + ' \u00b7 Report ' + escapeHtml(dateLabel(reportDate)))
      + '</small></div>'
      + '<label class="basket-quantity">Quantity<input type="number" min="0.25" step="' + basketQuantityStep(unit) + '" value="' + escapeHtml(quantity) + '" data-basket-quantity="' + escapeHtml(entry.commodity) + '" aria-label="Quantity for ' + escapeHtml(entry.commodity) + '"><span>' + escapeHtml(unit) + '</span></label>'
      + '<div class="basket-line-value"><b>' + (currentCost == null ? '\u2014' : money(currentCost)) + '</b><small class="' + comparisonTone + '">' + escapeHtml(comparisonText) + '</small></div>'
      + '<button class="basket-remove" type="button" data-basket-remove="' + escapeHtml(entry.commodity) + '" aria-label="Remove ' + escapeHtml(entry.commodity) + '">&times;</button>'
      + '</article>';
  }).join("");
  renderHouseholdBasketSummary();
}

function renderHouseholdBasketSummary() {
  const result = state.basketResult;
  const currentTotal = result?.status === "ok" ? Number(result.current_basket_cost) : null;
  $("basketCurrentTotal").textContent = currentTotal == null ? "\u2014" : money(currentTotal);
  $("basketComparedWith").textContent = result?.status === "ok"
    ? "Compared with report around " + dateLabel(result.comparison_target_date)
    : "India national retail averages \u00b7 latest available reports";
  const change = $("basketChange");
  const coverage = $("basketCoverage");
  const impact = $("basketImpactList");
  if (!result || result.status !== "ok") {
    change.className = "basket-change";
    change.textContent = result?.message || "Update your basket to compare reported prices.";
    coverage.textContent = state.basketItems.length ? "Your quantities are saved in this browser." : "Add a few regular items to get started.";
    impact.innerHTML = "";
    return;
  }
  if (result.additional_cost == null) {
    change.className = "basket-change neutral";
    change.textContent = "No reliable period comparison yet";
  } else {
    const delta = Number(result.additional_cost);
    const pct = result.additional_cost_pct == null ? "" : " (" + (Number(result.additional_cost_pct) > 0 ? "+" : "") + Number(result.additional_cost_pct).toFixed(2) + "%)";
    change.className = "basket-change " + (delta > 0.005 ? "up" : delta < -0.005 ? "down" : "neutral");
    change.textContent = (delta > 0.005 ? "\u2191 " : delta < -0.005 ? "\u2193 " : "") + (delta < 0 ? "\u2212" : delta > 0 ? "+" : "") + money(Math.abs(delta)) + pct + " on matched items";
  }
  const priced = Number(result.priced_items || 0);
  const selected = Number(result.selected_items || state.basketItems.length);
  const compared = Number(result.compared_items || 0);
  if (result.comparison_complete) {
    coverage.textContent = compared + " of " + selected + " selected items matched on date, source and unit.";
  } else {
    coverage.textContent = compared + " of " + selected + " selected items have a close earlier match. "
      + (priced < selected ? (selected - priced) + " item(s) have no recent price." : "The change applies only to matched items.");
  }
  const drivers = (result.line_items || []).filter((item) => item.difference != null)
    .sort((a, b) => Math.abs(Number(b.difference)) - Math.abs(Number(a.difference))).slice(0, 4);
  if (drivers.length) {
    const max = Math.max(...drivers.map((item) => Math.abs(Number(item.difference))), 0.01);
    impact.innerHTML = '<div class="basket-impact-title">What moved your basket</div>' + drivers.map((item) => {
      const difference = Number(item.difference);
      const width = Math.max(3, Math.abs(difference) / max * 100);
      const tone = difference > 0.005 ? "up" : difference < -0.005 ? "down" : "flat";
      return '<div class="basket-impact-row"><div><span>' + escapeHtml(item.commodity) + '</span><b class="' + tone + '">' + (difference < 0 ? "\u2212" : difference > 0 ? "+" : "") + money(Math.abs(difference)) + '</b></div><span class="basket-impact-track"><i class="' + tone + '" style="width:' + width.toFixed(1) + '%"></i></span></div>';
    }).join("");
  } else {
    impact.innerHTML = '<div class="basket-impact-title">What moved your basket</div><p class="basket-impact-empty">A like-for-like earlier observation is not available for this selection yet.</p>';
  }
  if (result.unavailable_items?.length) {
    impact.innerHTML += '<details class="basket-unavailable"><summary>Items not fully comparable (' + result.unavailable_items.length + ')</summary><ul>'
      + result.unavailable_items.map((item) => '<li><b>' + escapeHtml(item.commodity) + ':</b> ' + escapeHtml(item.reason) + '</li>').join("")
      + '</ul></details>';
  }
}

function refreshHouseholdBasketCatalog() {
  const catalog = getHouseholdBasketCatalog();
  if (!catalog.length) {
    $("basketLines").innerHTML = '<div class="basket-empty">National retail items are still loading. Please try again after the price report is available.</div>';
    return;
  }
  const available = new Set(catalog.map((item) => item.commodity));
  if (!state.basketInitialized) {
    if (!state.basketHasSavedList) {
      state.basketItems = DEFAULT_BASKET_ITEMS.filter((item) => available.has(item.commodity)).map((item) => ({ ...item }));
    }
    state.basketInitialized = true;
  }
  state.basketItems = state.basketItems.filter((item) => available.has(item.commodity));
  if (!state.basketItems.length && !state.basketHasSavedList) {
    state.basketItems = DEFAULT_BASKET_ITEMS.filter((item) => available.has(item.commodity)).map((item) => ({ ...item }));
  }
  persistHouseholdBasket();
  renderHouseholdBasket();
  if (state.basketItems.length) calculateHouseholdBasket();
}

async function calculateHouseholdBasket() {
  if (!state.basketItems.length || state.basketBusy || !state.api) return;
  state.basketBusy = true;
  $("calculateBasket").disabled = true;
  $("calculateBasket").textContent = "Comparing reports\u2026";
  $("basketCoverage").textContent = "Checking matching dates, units and source records\u2026";
  try {
    const quantities = Object.fromEntries(state.basketItems.map((item) => [item.commodity, Number(item.quantity)]));
    state.basketResult = await request("/analytics/basket", {
      method: "POST",
      body: JSON.stringify({
        quantities,
        geography: "India",
        source: "observed",
        comparison_days: Number($("basketComparisonDays").value || 7),
      }),
    });
  } catch (_error) {
    state.basketResult = null;
    $("basketCoverage").textContent = "The basket comparison service is temporarily unavailable. Your saved list is unchanged.";
  } finally {
    state.basketBusy = false;
    $("calculateBasket").textContent = "Update basket";
    renderHouseholdBasket();
  }
}

function initHouseholdBasket() {
  $("addBasketItem").addEventListener("click", () => {
    const commodity = $("basketItemSelect").value;
    if (!commodity || state.basketItems.some((item) => item.commodity === commodity)) return;
    state.basketItems.push({ commodity, quantity: 1 });
    persistHouseholdBasket();
    renderHouseholdBasket();
    calculateHouseholdBasket();
  });
  $("resetBasket").addEventListener("click", () => {
    const available = new Set(getHouseholdBasketCatalog().map((item) => item.commodity));
    state.basketItems = DEFAULT_BASKET_ITEMS.filter((item) => available.has(item.commodity)).map((item) => ({ ...item }));
    state.basketResult = null;
    persistHouseholdBasket();
    renderHouseholdBasket();
    calculateHouseholdBasket();
  });
  $("calculateBasket").addEventListener("click", calculateHouseholdBasket);
  $("basketComparisonDays").addEventListener("change", () => {
    state.basketResult = null;
    renderHouseholdBasket();
    calculateHouseholdBasket();
  });
  $("basketLines").addEventListener("change", (event) => {
    const input = event.target.closest("[data-basket-quantity]");
    if (!input) return;
    const commodity = input.dataset.basketQuantity;
    const quantity = Number(input.value);
    if (!Number.isFinite(quantity) || quantity <= 0) {
      input.setCustomValidity("Enter a quantity greater than zero.");
      input.reportValidity();
      return;
    }
    input.setCustomValidity("");
    const item = state.basketItems.find((entry) => entry.commodity === commodity);
    if (item) item.quantity = quantity;
    persistHouseholdBasket();
    state.basketResult = null;
    renderHouseholdBasket();
    $("basketCoverage").textContent = "Quantity changed. Update the basket to recalculate the comparison.";
  });
  $("basketLines").addEventListener("click", (event) => {
    const button = event.target.closest("[data-basket-remove]");
    if (!button) return;
    state.basketItems = state.basketItems.filter((item) => item.commodity !== button.dataset.basketRemove);
    state.basketResult = null;
    persistHouseholdBasket();
    renderHouseholdBasket();
    if (state.basketItems.length) calculateHouseholdBasket();
  });
}


// --- Consumer-facing protein prices, on-demand explanations and adaptive appearance ---
function nonvegMoney(value, digits = 2) {
  return "₹" + Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: digits });
}

function findCityOptions(data) {
  const names = new Set();
  [...(data.eggs || []), ...(data.broilers || [])].forEach((item) => {
    if (item.city) names.add(item.city);
  });
  return [...names].sort((a, b) => a.localeCompare(b, "en-IN"));
}

function nonvegChange(item) {
  const change = item.change || {};
  if (change.direction === "up") return '<span class="nonveg-change up">' + escapeHtml(change.label || "Rate increased") + '</span>';
  if (change.direction === "down") return '<span class="nonveg-change down">' + escapeHtml(change.label || "Rate decreased") + '</span>';
  return '<span class="nonveg-change flat">' + escapeHtml(change.label || "No change reported") + '</span>';
}

const PRODUCE_IMAGE_KEYS = {
  tomato: "tomato",
  onion: "onion",
  potato: "potato",
  brinjal: "brinjal",
  eggplant: "brinjal",
  "lady finger": "lady-finger",
  "lady-finger": "lady-finger",
  okra: "lady-finger",
  "green chilli": "green-chilli",
  "green-chilli": "green-chilli",
  carrot: "carrot",
  cabbage: "cabbage",
  cauliflower: "cauliflower",
  beans: "french-beans",
  "french beans": "french-beans",
  "flat beans": "flat-beans",
  "cluster beans": "cluster-beans",
  "green capsicum": "capsicum",
  cucumber: "cucumber",
  beetroot: "beetroot",
  "ridge gourd": "ridge-gourd",
  "bitter gourd": "bitter-gourd",
  ginger: "ginger",
  garlic: "garlic",
  "sweet potato": "sweet-potato",
  jaggery: "jaggery",
  gur: "jaggery",
  maida: "maida",
  "masoor dal": "masoor-dal",
  "red lentils": "masoor-dal",
  milk: "milk",
  "moong dal": "moong-dal",
  "mung dal": "moong-dal",
  "mustard oil": "mustard-oil",
  "palm oil": "palm-oil",
  "red chilli": "red-chilli",
  "red chili": "red-chilli",
};

const VEGETABLE_EMOJI = {
  tomato: "🍅",
  onion: "🧅",
  potato: "🥔",
  brinjal: "🍆",
  "lady finger": "🫛",
  "green chilli": "🌶️",
  carrot: "🥕",
  cabbage: "🥬",
  cauliflower: "🥦",
  beans: "🫘",
  "flat beans": "🫛",
  "cluster beans": "🫛",
  "green capsicum": "🫑",
  cucumber: "🥒",
  beetroot: "🫜",
  "ridge gourd": "🥒",
  "bitter gourd": "🥒",
  ginger: "🫚",
  garlic: "🧄",
  "sweet potato": "🍠",
};

function imageSlug(name) {
  const key = String(name || "").trim().toLowerCase();
  return PRODUCE_IMAGE_KEYS[key] || key.replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function produceImageMarkup(name, className = "rate-item-image") {
  const slug = imageSlug(name);
  const asset = state.produceImageManifest?.[slug];
  if (asset?.path) {
    const title = [asset.title, asset.license, asset.artist].filter(Boolean).join(" · ");
    return '<img class="' + className + '" src="' + escapeHtml(asset.path) + '" alt="' + escapeHtml(name) + '" title="' + escapeHtml(title) + '" loading="lazy" decoding="async">';
  }
  const emoji = VEGETABLE_EMOJI[String(name || "").trim().toLowerCase()] || "✳";
  return '<span class="produce-image-fallback" role="img" aria-label="' + escapeHtml(name) + '">' + emoji + '</span>';
}

function vegetableImageMarkup(item) {
  const name = String(item.displayName || item.commodity || "");
  const slug = imageSlug(name);
  const asset = state.produceImageManifest?.[slug];
  if (asset?.path) {
    const title = [asset.title, asset.license, asset.artist].filter(Boolean).join(" · ");
    return '<img class="vegetable-product-photo" src="' + escapeHtml(asset.path) + '" alt="' + escapeHtml(name) + '" title="' + escapeHtml(title) + '" loading="lazy" decoding="async">';
  }
  const emoji = VEGETABLE_EMOJI[name.trim().toLowerCase()] || "🥬";
  return '<div class="vegetable-photo-fallback" role="img" aria-label="' + escapeHtml(name) + '"><span>' + emoji + '</span></div>';
}

async function loadProduceImageManifest() {
  try {
    const response = await fetch("/assets/produce/manifest.json", { cache: "force-cache" });
    if (!response.ok) return;
    const manifest = await response.json();
    state.produceImageManifest = manifest && typeof manifest === "object" ? manifest : {};
    renderVegetableRates();
    renderDailyRates();
  } catch (_error) {
    // The price data remains usable when photo credits or photo metadata are offline.
  }
}

function renderVegetableCard(item, index) {
  const askId = "vegetable-" + item.slug + "-" + index;
  state.assistantItems[askId] = {
    ...item,
    id: askId,
    sourceKind: "hood-vegetable",
    displayUnit: "kg",
    price: item.typical,
  };
  return '<article class="vegetable-price-card">'
    + '<div class="vegetable-photo-wrap">' + vegetableImageMarkup(item)
    + '<span class="vegetable-photo-tag">LOCAL SHOP</span></div>'
    + '<div class="vegetable-card-body">'
    + '<div class="vegetable-card-title"><h3>' + escapeHtml(item.displayName || item.commodity) + '</h3><span>' + item.shopCount + ' shops</span></div>'
    + '<div class="vegetable-price-main"><strong>' + nonvegMoney(item.typical, 0) + '</strong><span>/ kg</span></div>'
    + '<div class="vegetable-range"><span>Low <b>' + nonvegMoney(item.lowest, 0) + '</b></span><span>High <b>' + nonvegMoney(item.highest, 0) + '</b></span></div>'
    + '<div class="vegetable-card-foot"><span>Report ' + escapeHtml(dateLabel(item.reportDate)) + '</span><a href="' + escapeHtml(item.sourceUrl) + '" target="_blank" rel="noreferrer">Source ↗</a></div>'
    + '<button type="button" class="rate-ask-button vegetable-ask-button" data-ask-id="' + escapeHtml(askId) + '"><span aria-hidden="true">✦</span> Ask about this price</button>'
    + '</div></article>';
}

function renderVegetableRates() {
  const container = $("vegetableCards");
  if (!container) return;
  const dataset = state.nonvegData?.vegetableRates;
  const rows = dataset?.items || [];
  if (!rows.length) {
    $("vegetableUpdated").textContent = "Current shop report unavailable";
    container.innerHTML = '<div class="daily-empty">A current dated vegetable shop report is unavailable. <a href="https://thehoodapp.in/price/vegetables" target="_blank" rel="noreferrer">Open the local shop source</a>.</div>';
    return;
  }

  const query = String(state.vegetableSearch || "").trim().toLocaleLowerCase("en-IN");
  const filtered = rows
    .filter((item) => !query || String(item.displayName || item.commodity).toLocaleLowerCase("en-IN").includes(query))
    .sort((a, b) => String(a.displayName || a.commodity).localeCompare(String(b.displayName || b.commodity), "en-IN"));

  $("vegetableUpdated").textContent = "Updated " + (dataset.updatedTime || "today")
    + " · Report " + dateLabel(dataset.reportDate) + " · " + filtered.length + " of " + rows.length + " items";
  container.innerHTML = filtered.length
    ? filtered.map(renderVegetableCard).join("")
    : '<div class="daily-empty">No vegetable matches "' + escapeHtml(query) + '". Try onion, tomato or beans.</div>';
}

function renderNonvegCard(item, index) {
  const askId = "protein-" + item.id + "-" + index;
  state.assistantItems[askId] = { ...item, id: item.id, sourceKind: "poultry" };
  const isEgg = item.type === "egg";
  const priceNote = isEgg
    ? "Suggested NECC-zone reference · not a shop price"
    : "Live-bird rate · not dressed chicken meat";
  const unit = isEgg ? "per egg" : "per kg live weight";
  const icon = isEgg ? "🥚" : item.type === "cullbird" ? "🐓" : "🐔";
  const extra = isEgg && item.trayPrice != null
    ? '<div class="nonveg-tray"><span>Tray of 30</span><b>' + nonvegMoney(item.trayPrice) + '</b></div>'
    : "";
  return '<article class="nonveg-rate-card">'
    + '<div class="nonveg-card-top"><div class="nonveg-product"><span class="nonveg-product-icon" aria-hidden="true">' + icon + '</span>'
    + '<div><b>' + escapeHtml(item.commodity) + '</b><small>' + escapeHtml(item.city) + ' · ' + (isEgg ? "Egg market reference" : "Poultry market reference") + '</small></div></div>'
    + nonvegChange(item) + '</div>'
    + '<div class="nonveg-price-row"><div><strong>' + nonvegMoney(item.price, 2) + '</strong><span>' + unit + '</span></div>'
    + (extra ? extra : '<span class="nonveg-live-label">Published market rate</span>') + '</div>'
    + '<p class="nonveg-meaning">' + priceNote + '</p>'
    + '<div class="nonveg-card-footer"><span>Report date <b>' + escapeHtml(dateLabel(item.reportDate)) + '</b></span>'
    + '<a href="' + escapeHtml(item.detailsUrl || item.sourceUrl) + '" target="_blank" rel="noreferrer">Source details ↗</a></div>'
    + '<button type="button" class="rate-ask-button nonveg-ask-button" data-ask-id="' + escapeHtml(askId) + '"><span aria-hidden="true">✦</span> Ask about this price</button>'
    + '</article>';
}

function renderHoodRateCard(item, index) {
  const askId = "hood-" + item.id + "-" + index;
  state.assistantItems[askId] = { ...item, id: item.id, sourceKind: "hood" };
  const unit = item.unit === "dozen" ? "dozen" : "kg";
  const range = nonvegMoney(item.lowest, 0) + " – " + nonvegMoney(item.highest, 0);
  const typical = nonvegMoney(item.typical, 0);
  const count = item.shopCount == null ? "Live shops" : item.shopCount + " shops";
  return '<article class="nonveg-rate-card hood-retail-card">'
    + '<div class="nonveg-card-top"><div class="nonveg-product"><span class="nonveg-product-icon" aria-hidden="true">'
    + (item.category === "eggs" ? "🥚" : item.category === "chicken" ? "🍗" : "🍖")
    + '</span><div><b>' + escapeHtml(item.commodity) + '</b><small>Hyderabad · Retail shop prices</small></div></div>'
    + '<span class="hood-retail-pill">SHOP PRICE</span></div>'
    + '<div class="hood-price-main"><strong>' + typical + '</strong><span>/ ' + unit + '</span></div>'
    + '<div class="hood-price-range"><span>Low <b>' + nonvegMoney(item.lowest, 0) + '</b></span><span>High <b>' + nonvegMoney(item.highest, 0) + '</b></span></div>'
    + '<p class="nonveg-meaning">' + escapeHtml(item.rateMeaning) + '</p>'
    + '<div class="nonveg-card-footer"><span>' + count + ' · <b>' + escapeHtml(dateLabel(item.reportDate)) + '</b>'
    + (item.updatedTime ? ' · ' + escapeHtml(item.updatedTime) : '') + '</span>'
    + '<a href="' + escapeHtml(item.sourceUrl) + '" target="_blank" rel="noreferrer">Source ↗</a></div>'
    + '<button type="button" class="rate-ask-button nonveg-ask-button" data-ask-id="' + escapeHtml(askId) + '"><span aria-hidden="true">✦</span> Ask about this price</button>'
    + '</article>';
}

function renderHoodRates() {
  const data = state.nonvegData;
  const container = $("hoodCards");
  if (!container) return;
  const rows = data?.localShopRates || [];
  if (!rows.length) {
    container.innerHTML = '<div class="daily-empty">Local shop prices are temporarily unavailable. <a href="https://thehoodapp.in/price" target="_blank" rel="noreferrer">Open Hood prices</a>.</div>';
    $("hoodUpdated").textContent = "Shop price source unavailable";
    return;
  }
  const latest = rows.reduce((max, item) => String(item.reportDate || "") > max ? String(item.reportDate) : max, "");
  const updateTimes = [...new Set(rows.map((item) => item.updatedTime).filter(Boolean))];
  $("hoodUpdated").textContent = "Shop listings · " + dateLabel(latest)
    + (updateTimes.length ? " · updated " + updateTimes[0] : "");
  container.innerHTML = rows.map(renderHoodRateCard).join("");
}

function renderNonvegRates() {
  const data = state.nonvegData;
  if (!data || !data.eggs || !data.broilers) return;
  const city = state.nonvegCity || "Hyderabad";
  const eggs = data.eggs.filter((item) => item.city === city);
  const broilers = data.broilers.filter((item) => item.city === city);
  const rows = [...eggs.slice(0, 1), ...broilers.slice(0, 1)];
  const updated = data.provider?.updatedTime ? " - Publisher update " + data.provider.updatedTime : "";
  $("nonvegUpdated").textContent = data.provider
    ? "Poultry trade report " + dateLabel(data.provider.reportDate) + updated
      + " - " + (data.eggs.length + data.broilers.length) + " market rates"
    : "Poultry trade report temporarily unavailable";
  $("nonvegCards").innerHTML = rows.length
    ? rows.map(renderNonvegCard).join("")
    : '<div class="daily-empty">No egg or broiler report is available for ' + escapeHtml(city) + '. Try another market.</div>';
}

async function loadNonvegRates() {
  const container = $("nonvegCards");
  try {
    const response = await fetch("/api/nonveg", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok || !data || data.status !== "ok") {
      throw new Error(data?.message || "The poultry source is temporarily unavailable.");
    }
    state.nonvegData = data;
    const select = $("nonvegCity");
    const cities = findCityOptions(data);
    select.innerHTML = cities.length
      ? cities.map((city) => '<option value="' + escapeHtml(city) + '">' + escapeHtml(city) + '</option>').join("")
      : '<option value="Hyderabad">Hyderabad</option>';
    state.nonvegCity = cities.includes("Hyderabad") ? "Hyderabad" : (cities[0] || "Hyderabad");
    select.value = state.nonvegCity;
    renderNonvegRates();
    renderHoodRates();
    renderVegetableRates();
  } catch (_error) {
    $("nonvegUpdated").textContent = "The poultry publisher could not be reached. Check the source pages directly.";
    container.innerHTML = '<div class="daily-empty">Dated egg and broiler rates are temporarily unavailable. <a href="https://eggandchickenrates.in/" target="_blank" rel="noreferrer">Open the publisher</a>.</div>';
    renderVegetableRates();
  }
}

function addAssistantMessage(role, content, sources = []) {
  const area = $("priceAiMessages");
  const node = document.createElement("div");
  node.className = "ai-message " + (role === "assistant" ? "assistant" : "user");
  const label = document.createElement("span");
  label.className = "ai-message-label";
  label.textContent = role === "assistant" ? "RATEORA AI" : "YOU";
  const paragraph = document.createElement("p");
  paragraph.textContent = content;
  node.append(label, paragraph);
  if (sources.length) {
    const links = document.createElement("div");
    links.className = "ai-source-links";
    sources.forEach((source) => {
      if (!source || !/^https:\/\//i.test(String(source.url || ""))) return;
      const link = document.createElement("a");
      link.href = source.url;
      link.target = "_blank";
      link.rel = "noreferrer";
      link.textContent = String(source.label || "Source");
      links.appendChild(link);
    });
    if (links.childElementCount) node.appendChild(links);
  }
  area.appendChild(node);
  area.scrollTop = area.scrollHeight;
  return node;
}

function openPriceAssistant(item) {
  if (!item) return;
  state.assistantItem = item;
  state.assistantHistory = [];
  state.assistantBusy = false;
  const dialog = $("priceAiDialog");
  const isPoultry = item.sourceKind === "poultry";
  const isHood = item.sourceKind === "hood";
  const isHoodVegetable = item.sourceKind === "hood-vegetable";
  const isLocalShop = isHood || isHoodVegetable;
  const price = isPoultry ? item.price : isLocalShop ? item.typical : item.latest_price;
  const unit = isPoultry ? item.displayUnit : isLocalShop ? item.displayUnit : shortUnit(item.base_unit);
  const reportDate = isPoultry || isLocalShop ? item.reportDate : item.latest_date;
  const meaning = isPoultry || isLocalShop ? item.rateMeaning : "Published national average; not a quote from every local shop.";
  $("priceAiTitle").textContent = "Understand " + String(item.displayName || item.commodity || "this price");
  $("priceAiContext").innerHTML = '<div class="ai-context-name"><b>' + escapeHtml(item.commodity) + '</b><span>' + escapeHtml(item.geography || item.city || "India") + '</span></div>'
    + '<div class="ai-context-price"><strong>' + nonvegMoney(price) + '</strong><span>per ' + escapeHtml(unit) + '</span></div>'
    + '<div class="ai-context-meta"><span>Report ' + escapeHtml(dateLabel(reportDate)) + '</span><span>' + escapeHtml(meaning) + '</span></div>';
  $("priceAiMessages").replaceChildren();
  addAssistantMessage("assistant", "I'll use the dated report for this item, compare matching market evidence where it exists, and separate confirmed facts from possible explanations. Ask me what changed or what you can do next.");
  $("priceAiStatus").textContent = state.aiAuthReady
    ? "Secure backend connection available · model checked when you ask"
    : "On-demand assistant · model connection not verified";
  $("priceAiInput").value = "";
  if (!dialog.open) dialog.showModal();
  window.setTimeout(() => $("priceAiInput").focus(), 80);
}

async function sendPriceQuestion(question) {
  const textValue = String(question || "").trim();
  if (!textValue || !state.assistantItem || state.assistantBusy) return;
  state.assistantBusy = true;
  $("priceAiSend").disabled = true;
  $("priceAiInput").disabled = true;
  addAssistantMessage("user", textValue);
  state.assistantHistory.push({ role: "user", content: textValue });
  const pending = addAssistantMessage("assistant", "Checking the dated price evidence…");
  pending.classList.add("is-pending");
  $("priceAiStatus").textContent = "Checking source evidence";
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item: state.assistantItem,
        question: textValue,
        history: state.assistantHistory.slice(0, -1).slice(-6),
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result?.error || "The explanation could not be loaded.");
    pending.remove();
    const answer = result.answer || result.explanation || "The available reports do not provide enough evidence to answer that yet.";
    const verificationRequired = result.gatewayError === "customer_verification_required";
    if (verificationRequired) {
      const activation = "\n\nTo activate model answers, the Vercel team needs a valid payment method on file to unlock its included AI Gateway credits. RATEORA is not purchasing credits or enabling automatic top-ups. Once the team verification is complete, ask this question again.";
      addAssistantMessage("assistant", answer + activation, [
        ...(result.sources || []),
        { label: "Open Vercel AI Gateway", url: "https://vercel.com/ai-gateway" },
        { label: "Vercel AI Gateway pricing and free credits", url: "https://vercel.com/docs/ai-gateway/pricing" },
      ]);
      $("priceAiStatus").textContent = "AI paused - Vercel account verification needed";
    } else {
      addAssistantMessage("assistant", answer, result.sources || []);
      $("priceAiStatus").textContent = result.aiAvailable
        ? "AI explanation · " + String(result.model || "connected model")
        : "Evidence-based fallback · " + String(result.mode || "AI unavailable").replaceAll("_", " ");
    }
    state.assistantHistory.push({ role: "assistant", content: answer });
  } catch (error) {
    pending.remove();
    addAssistantMessage("assistant", "I couldn't retrieve an explanation just now. Please try again shortly. " + error.message);
    $("priceAiStatus").textContent = "Explanation service unavailable";
  } finally {
    state.assistantBusy = false;
    $("priceAiSend").disabled = false;
    $("priceAiInput").disabled = false;
    $("priceAiInput").focus();
  }
}

function initPriceAssistant() {
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-ask-id]");
    if (trigger) {
      openPriceAssistant(state.assistantItems[trigger.dataset.askId]);
    }
  });
  $("priceAiClose").addEventListener("click", () => $("priceAiDialog").close());
  $("priceAiDialog").addEventListener("click", (event) => {
    if (event.target === $("priceAiDialog")) $("priceAiDialog").close();
  });
  $("priceAiForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const value = $("priceAiInput").value;
    $("priceAiInput").value = "";
    sendPriceQuestion(value);
  });
  document.querySelectorAll("[data-ai-prompt]").forEach((button) => {
    button.addEventListener("click", () => sendPriceQuestion(button.dataset.aiPrompt));
  });
}

function weatherLabel(code) {
  const weather = Number(code);
  if (weather === 0) return "clear";
  if (weather <= 3) return "cloudy";
  if ([45, 48].includes(weather)) return "foggy";
  if ([51, 53, 55, 56, 57].includes(weather)) return "drizzle";
  if ([61, 63, 65, 66, 67, 80, 81, 82].includes(weather)) return "rain";
  if ([71, 73, 75, 77, 85, 86].includes(weather)) return "snow";
  if ([95, 96, 99].includes(weather)) return "thunderstorms";
  return "current weather";
}

function setTheme(theme, label) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#111b1a" : "#f4f0e7");
  $("themeState").textContent = label;
}

function localTimeTheme() {
  const hour = new Date().getHours();
  return hour >= 18 || hour < 6 ? "dark" : "light";
}

let themeRefreshTimer = null;
let cachedWeather = null;

async function resolveAutomaticTheme() {
  if ($("themeMode").value !== "auto") return;
  const fallback = localTimeTheme();
  setTheme(fallback, "Auto · checking local weather");
  let geo = null;
  try {
    if (navigator.geolocation) {
      geo = await new Promise((resolve) => {
        navigator.geolocation.getCurrentPosition(
          (position) => resolve({
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
          }),
          () => resolve(null),
          { enableHighAccuracy: false, timeout: 7000, maximumAge: 30 * 60 * 1000 },
        );
      });
    }
  } catch (_error) {
    geo = null;
  }

  if (geo) {
    try {
      const params = new URLSearchParams({
        latitude: String(geo.latitude),
        longitude: String(geo.longitude),
        current: "temperature_2m,weather_code,cloud_cover,is_day",
        timezone: "auto",
        forecast_days: "1",
      });
      const response = await fetch("https://api.open-meteo.com/v1/forecast?" + params.toString(), {
        cache: "no-store",
        signal: AbortSignal.timeout(7000),
      });
      if (response.ok) {
        const data = await response.json();
        const current = data.current || {};
        cachedWeather = {
          temperature: current.temperature_2m,
          code: current.weather_code,
          cloud: current.cloud_cover,
          isDay: current.is_day,
        };
      }
    } catch (_error) {
      cachedWeather = null;
    }
  }

  const weather = cachedWeather;
  const weatherDark = weather && (
    [45, 48, 51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 99].includes(Number(weather.code))
    || Number(weather.cloud) >= 85
  );
  const theme = fallback === "dark" || weatherDark ? "dark" : "light";
  const weatherText = weather
    ? Math.round(Number(weather.temperature)) + "°C · " + weatherLabel(weather.code)
    : (fallback === "dark" ? "night-time" : "daytime");
  if ($("themeMode").value === "auto") setTheme(theme, "Auto · " + weatherText);
}

function applyThemePreference() {
  const mode = $("themeMode").value;
  if (themeRefreshTimer) window.clearInterval(themeRefreshTimer);
  if (mode === "light" || mode === "dark") {
    setTheme(mode, "Manual · " + (mode === "light" ? "Light" : "Dark"));
    return;
  }
  resolveAutomaticTheme();
  themeRefreshTimer = window.setInterval(() => {
    if (!document.hidden && $("themeMode").value === "auto") resolveAutomaticTheme();
  }, 90 * 60 * 1000);
}

function initTheme() {
  const select = $("themeMode");
  let stored = "auto";
  try { stored = localStorage.getItem("rateora_theme_mode") || localStorage.getItem("pricepath_theme_mode") || "auto"; } catch (_error) {}
  if (!["auto", "light", "dark"].includes(stored)) stored = "auto";
  select.value = stored;
  select.addEventListener("change", () => {
    try { localStorage.setItem("rateora_theme_mode", select.value); } catch (_error) {}
    applyThemePreference();
  });
  applyThemePreference();
}

$("vegetableSearch").addEventListener("input", (event) => {
  state.vegetableSearch = event.target.value || "";
  renderVegetableRates();
});

$("nonvegCity").addEventListener("change", (event) => {
  state.nonvegCity = event.target.value;
  renderNonvegRates();
});

initTheme();
initPriceAssistant();
initHouseholdBasket();
loadNonvegRates();

loadProduceImageManifest(); // load credited product photos
