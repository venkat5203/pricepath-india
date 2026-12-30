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
  vegetableView: "shops",
  vegetableMarketFilter: "",
  priceLocationState: "Telangana",
  priceLocationDistrict: "Hyderabad",
  assistantLocation: null,
  vegetableMarketData: null,
  vegetableMarketError: null,
  vegetableMarketLoading: true,
  vegetableRefreshBusy: false,
  produceImageManifest: {},
  nonvegCity: "Hyderabad",
  assistantItem: null,
  assistantHistory: [],
  assistantBusy: false,
  aiAuthReady: false,
  feedbackReady: false,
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
  if (!state.api) throw new Error("Daily Basket is not connected. Configure PRICEPATH_API_BASE_URL in Vercel.");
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
  if (state.aiAuthReady) request("/health").then(data=>{state.feedbackReady=Boolean(data?.feedback_supported)}).catch(()=>{});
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
      ? "These CEDA modal prices are shown in the provider's returned values. The API response does not specify the unit, so Daily Basket does not convert or combine them with ₹/kg series."
      : mandi
        ? "The green wholesale, terracotta retail and ochre mandi lines describe different points in the chain. Mandi observations are upstream market prices; they are not the same shops or dates as national retail snapshots."
        : "Each line is a separate source and geography. A gap means that source did not report an observation for that date; Daily Basket does not interpolate or fill missing days.")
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
    const healthPromise = request("/health").catch(() => null);
    let briefing;
    try { briefing = await request("/analytics/weekly-briefing?window_days=7"); }
    catch (briefingError) { briefing = await buildClientBriefingFallback(); }
    state.briefing = briefing;
    renderDailyRates();
    refreshHouseholdBasketCatalog();
    request("/prices?source=observed&geography=India&limit=5000", {signal: AbortSignal.timeout(30000)}).then(rows => {
      state.dailyHistory = rows || [];
      renderDailyRates();
      refreshHouseholdBasketCatalog();
    }).catch(() => {});
    const health = await healthPromise;
    lastBriefingLoadAt = Date.now();
    $("briefNotice").hidden = true;
    $("briefNotice").textContent = "";
    if (health && health.status === "ok") $("briefUpdated").title = "Connected to the public price database. Report dates are supplied by publishers.";
  } catch (error) {
    if (!state.briefing) {
      $("briefNotice").hidden = false;
      $("briefNotice").textContent = "Daily Basket could not load the latest reported rates. Please refresh in a moment.";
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
    $("briefNotice").textContent = "Daily Basket could not connect to its market data service.";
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
  const valid = result?.status === "ok" && !state.basketBusy;
  $("copyBasket").disabled = !valid;
  $("printBasket").disabled = !valid;
  renderBasketBudget();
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
  // Preserve unavailable saved entries instead of silently removing user shopping items.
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
  state.basketResult = null;
  $("copyBasket").disabled = true;
  $("printBasket").disabled = true;
  const snapshot = JSON.stringify([state.basketItems, $("basketComparisonDays").value]);
  $("calculateBasket").disabled = true;
  $("calculateBasket").textContent = "Comparing reports\u2026";
  $("basketCoverage").textContent = "Checking matching dates, units and source records\u2026";
  try {
    const quantities = Object.fromEntries(state.basketItems.map((item) => [item.commodity, Number(item.quantity)]));
    const result = await request("/analytics/basket", {
      method: "POST",
      body: JSON.stringify({
        quantities,
        geography: "India",
        source: "observed",
        comparison_days: Number($("basketComparisonDays").value || 7),
      }),
    });
    if (snapshot === JSON.stringify([state.basketItems, $("basketComparisonDays").value])) state.basketResult = result;
  } catch (_error) {
    state.basketResult = null;
    $("basketCoverage").textContent = "The basket comparison service is temporarily unavailable. Your saved list is unchanged.";
  } finally {
    state.basketBusy = false;
    $("calculateBasket").textContent = "Update basket";
    renderHouseholdBasket();
    if (snapshot !== JSON.stringify([state.basketItems, $("basketComparisonDays").value]) && state.basketItems.length) calculateHouseholdBasket();
  }
}

async function renderBasketBudget() {
  const budget = Number($("basketBudget").value);
  const result = state.basketResult;
  const el = $("basketBudgetStatus");
  if (!Number.isFinite(budget) || budget <= 0 || !result || result.status !== "ok" || state.basketBusy) {
    el.textContent = "";
    return;
  }
  const { budgetCoverage } = await import("/lib/basket-summary.js");
  const summary = budgetCoverage(result, budget);
  if (!summary || result !== state.basketResult || budget !== Number($("basketBudget").value)) return;
  const remaining = summary.difference;
  el.textContent = summary.complete
    ? (remaining >= 0 ? money(remaining) + " below your budget" : money(-remaining) + " over your budget")
    : "Reported subtotal only; budget coverage is incomplete because some selected prices are unavailable.";
}

function initHouseholdBasket() {
  $("basketBudget").addEventListener("input", renderBasketBudget);
  $("copyBasket").addEventListener("click", async () => {
    try {
      const { makeBasketSummary } = await import("/lib/basket-summary.js");
      const summary = makeBasketSummary(state.basketResult, money);
      if (!summary || state.basketBusy) return;
      await navigator.clipboard.writeText(summary);
      $("basketShareStatus").textContent = "Summary copied. Share it wherever you choose.";
    } catch (_) {
      $("basketShareStatus").textContent = "Clipboard unavailable. Use Print basket instead.";
    }
  });
  $("printBasket").addEventListener("click", () => {
    if (state.basketResult?.status === "ok" && !state.basketBusy) window.print();
  });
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

const PRODUCE_ART = {
  tomato: '<ellipse cx="60" cy="66" rx="37" ry="34" fill="#d94d40"/><path d="M60 38l-8-13 12 7 12-8-4 14 15 2-14 8-13-5-12 6-3-12-13 1 11-9z" fill="#527d48"/><path d="M39 51q11-12 24-9" fill="none" stroke="#f6a096" stroke-width="5" stroke-linecap="round"/>',
  onion: '<path d="M60 24C50 34 29 42 28 68c-1 22 15 38 32 38s33-16 32-38C91 42 70 34 60 24z" fill="#a85a6d"/><path d="M60 25Q51 12 46 5M60 25Q67 11 76 4" fill="none" stroke="#56834b" stroke-width="7" stroke-linecap="round"/><path d="M46 48q-11 19 2 42" fill="none" stroke="#e8b7b9" stroke-width="4" stroke-linecap="round"/>',
  potato: '<path d="M22 58q-2-22 24-30 22-9 43 4 24 17 8 45-12 23-43 21-29-2-32-40z" fill="#b98b58"/><path d="M33 42q17-18 41-10" fill="none" stroke="#e3c18e" stroke-width="6" stroke-linecap="round"/><circle cx="43" cy="67" r="3" fill="#805b35"/><circle cx="75" cy="55" r="2.8" fill="#805b35"/><circle cx="70" cy="83" r="2.5" fill="#805b35"/>',
  brinjal: '<path d="M83 30q28 16 6 54-17 29-42 23-27-7-20-38 8-33 36-36 9-1 20-3z" fill="#70468d"/><path d="M84 28l15-13-4 17 9 8-18 1-10-8z" fill="#4e8047"/><path d="M56 43q-10 21-4 38" fill="none" stroke="#bda0d6" stroke-width="4" stroke-linecap="round"/>',
  "lady-finger": '<g fill="#4e9854" stroke="#2f6e3e" stroke-width="2"><path d="M30 88q-6-25 6-53 5-10 13 0 10 29 0 53-9 10-19 0z"/><path d="M57 92q-5-29 7-60 6-11 13 1 8 31-2 58-9 8-18 1z"/><path d="M80 87q-3-22 7-45 5-9 12 0 6 24-3 47-8 8-16-2z"/></g>',
  "green-chilli": '<path d="M25 51q29-36 66-22 13 6 3 16-15 5-28 20-25 27-46 16-11-8 5-30z" fill="#579344"/><path d="M84 31l15-12 1 16-10 9" fill="none" stroke="#3f713c" stroke-width="7" stroke-linecap="round"/><path d="M35 58q22-16 42-17" fill="none" stroke="#b1d481" stroke-width="4" stroke-linecap="round"/>',
  carrot: '<path d="M37 32q20-10 40 0l-18 75q-5 9-10 0z" fill="#e57c35"/><path d="M55 31q-8-19-24-18 16-4 22 11-1-18 13-24-9 15-5 29 8-17 26-17-19 9-24 24" fill="#4f904d"/><path d="M52 47l13 2M48 62l12 3M44 77l10 3" stroke="#f7b06b" stroke-width="3" stroke-linecap="round"/>',
  cabbage: '<circle cx="60" cy="62" r="38" fill="#80b66c"/><path d="M60 27q-27 10-25 36 5 26 25 36-4-29 0-72M60 27q27 10 25 36-5 26-25 36 4-29 0-72" fill="#a8cf8a" stroke="#5d945b" stroke-width="3"/><path d="M28 68q20-11 32-7 15-5 32 7" fill="none" stroke="#5d945b" stroke-width="3"/>',
  cauliflower: '<path d="M34 73q-18-14-8-30 13-14 24-4 4-22 23-18 20 4 17 24 18 4 13 23-4 17-24 14-24 18-45-9z" fill="#f3ecd8" stroke="#d8d0b8" stroke-width="3"/><path d="M47 75l-9 26 25-12 20 12-9-28" fill="#6b9e5b"/><circle cx="46" cy="51" r="9" fill="#fff8e9"/><circle cx="67" cy="42" r="10" fill="#fff8e9"/><circle cx="82" cy="59" r="9" fill="#fff8e9"/>',
  "french-beans": '<g fill="none" stroke="#4c9851" stroke-width="12" stroke-linecap="round"><path d="M22 87q22-53 76-59"/><path d="M29 100q30-47 76-53"/><path d="M30 71q25-32 60-31"/></g><g fill="#b8d78b"><circle cx="46" cy="71" r="2"/><circle cx="59" cy="56" r="2"/><circle cx="76" cy="43" r="2"/></g>',
  "flat-beans": '<path d="M19 83q25-59 88-58-14 46-54 70-22 13-34-12z" fill="#65a45e"/><path d="M29 82q30-33 65-48" fill="none" stroke="#c0dc8e" stroke-width="4"/><path d="M43 70l10 6M55 57l10 6M69 45l10 6" stroke="#3f8148" stroke-width="3"/>',
  "cluster-beans": '<g fill="none" stroke="#55a052" stroke-width="8" stroke-linecap="round"><path d="M34 95q-4-39 18-73"/><path d="M51 98q-1-43 21-75"/><path d="M68 98q4-44 25-69"/><path d="M84 94q6-37 18-51"/></g><g stroke="#b7d77e" stroke-width="2"><path d="M38 59l6 2M42 47l6 2M59 65l7 2M64 52l7 2M80 64l7 2M86 53l7 2"/></g>',
  capsicum: '<path d="M60 35q-17-20-34-4-15 15-7 42 8 33 29 31 11-3 12-12 2 9 14 12 22 2 29-31 7-27-9-42-17-16-34 4z" fill="#4c9152"/><path d="M60 38q-3-17 12-27 9-4 12 2-17 2-17 24" fill="#3d7544"/><path d="M29 53q-3 19 8 33" fill="none" stroke="#94c878" stroke-width="4" stroke-linecap="round"/>',
  cucumber: '<rect x="27" y="34" width="66" height="54" rx="27" transform="rotate(-25 60 60)" fill="#4f9253"/><path d="M35 67q26-25 51-34" fill="none" stroke="#a8cf7e" stroke-width="4" stroke-linecap="round"/><g fill="#2f713f"><circle cx="49" cy="52" r="2"/><circle cx="61" cy="65" r="2"/><circle cx="76" cy="49" r="2"/><circle cx="70" cy="77" r="2"/></g>',
  beetroot: '<path d="M59 39q-31-10-37 22-6 31 30 38 31 0 36-28 5-25-29-32z" fill="#8b405d"/><path d="M58 39q-2-22-20-25 20-2 23 18 10-22 29-17-23 8-25 25" fill="#5e9a59"/><path d="M57 95q4 14 0 20" stroke="#8b405d" stroke-width="5" stroke-linecap="round"/>',
  "ridge-gourd": '<rect x="24" y="45" width="76" height="33" rx="16" transform="rotate(-18 62 62)" fill="#5b9a54"/><path d="M31 54l15 34M49 48l16 34M68 43l16 34M86 41l12 28" stroke="#9bc77b" stroke-width="4" stroke-linecap="round"/><path d="M29 50l-7-10 14 2M94 42l8-12 3 17" fill="#4c8649"/>',
  "bitter-gourd": '<path d="M21 62q6-28 41-31 40-6 39 27-4 31-48 34-36 1-32-30z" fill="#4f8a4c"/><g fill="none" stroke="#8fbb6c" stroke-width="4"><path d="M28 47q10 12 2 26M43 38q11 14 3 33M61 34q10 15 4 36M79 37q10 12 5 31"/></g><path d="M99 54l11-9-4 19" fill="#477b43"/>',
  ginger: '<g fill="#b78b57" stroke="#8c653e" stroke-width="3"><path d="M25 67q-1-16 17-18 12-17 26-6 17-5 19 12 19 6 6 24-14 15-34 5-21 8-34-1-9-8 0-16z"/><path d="M49 53q-7-18 5-25 14-7 20 9"/></g><path d="M45 60l18 9M75 61l13 6" stroke="#d6b17a" stroke-width="4" stroke-linecap="round"/>',
  garlic: '<path d="M60 28q-31-6-36 31-4 37 35 52 41-15 37-52-5-37-36-31z" fill="#eee5d1" stroke="#c9bea7" stroke-width="3"/><path d="M60 28Q48 15 50 7M60 28Q72 13 70 5" stroke="#5a8952" stroke-width="6" stroke-linecap="round"/><path d="M60 33q-16 16-12 51M60 33q17 17 12 51M60 33v74" stroke="#d4c7b0" stroke-width="3" fill="none"/>',
  "sweet-potato": '<path d="M18 68q2-31 39-37 41-8 52 20 7 22-24 36-45 20-62-19z" fill="#bc7555"/><path d="M28 63q16-22 47-21" fill="none" stroke="#e8ae83" stroke-width="5" stroke-linecap="round"/><path d="M39 48l-8-14M89 86l10 7" stroke="#8b5546" stroke-width="4" stroke-linecap="round"/>',
  "raw-banana": '<path d="M28 25q15 62 58 70 15 2 19-11-52-7-61-63z" fill="#c5bd4c"/><path d="M27 24l-9-9 16-2M102 83l8-6-2 17" fill="#587f42"/><path d="M41 33q12 39 43 49" fill="none" stroke="#e8dd75" stroke-width="4"/>',
  "ivy-gourd": '<ellipse cx="60" cy="62" rx="20" ry="42" transform="rotate(28 60 62)" fill="#60a15a"/><path d="M42 39q12 20 9 42" stroke="#b6d58a" stroke-width="4" fill="none"/><path d="M66 25l2-14 7 12" stroke="#56874c" stroke-width="5" fill="none"/>',
  "leafy-vegetables": '<g fill="#5c9d54" stroke="#367b46" stroke-width="2"><path d="M57 100Q15 89 23 42 59 49 57 100z"/><path d="M62 100Q51 54 90 25 103 67 62 100z"/><path d="M59 99Q28 68 49 22 78 53 59 99z"/></g><path d="M60 102L47 40M60 101L87 43M60 101L57 30" stroke="#b6d68b" stroke-width="3"/>',
  "elephant-yam": '<path d="M25 55q4-28 35-31 40-2 43 31-3 35-41 42-36-5-37-42z" fill="#91765a"/><path d="M39 48q14-15 41-10" stroke="#c9aa83" stroke-width="5" fill="none" stroke-linecap="round"/><path d="M60 93l-4 16" stroke="#765d46" stroke-width="5"/>',
  colocasia: '<path d="M60 25q-37 1-36 39 2 37 36 51 35-14 36-51-1-38-36-39z" fill="#8e765b"/><path d="M60 34v63M38 55l44 26M82 54L40 82" stroke="#c2a986" stroke-width="3"/>',
  "bottle-gourd": '<path d="M60 18q-11 0-12 19-24 1-24 29 0 35 36 35t36-35q0-28-24-29-1-19-12-19z" fill="#86b76d"/><path d="M60 20v-9" stroke="#477c45" stroke-width="6" stroke-linecap="round"/><path d="M36 59q4-17 18-17" fill="none" stroke="#c4df9c" stroke-width="4" stroke-linecap="round"/>',
  drumstick: '<g fill="none" stroke="#659b4e" stroke-width="10" stroke-linecap="round"><path d="M25 89L87 25"/><path d="M42 101L103 40"/><path d="M18 69L68 20"/></g><g stroke="#b4d17f" stroke-width="3"><path d="M38 75l7 7M52 61l7 7M67 45l7 7M55 91l7 7M72 74l7 7M86 59l7 7"/></g>',
  "grocery-basket": '<path d="M22 51h76l-9 49H31z" fill="#bd8a50" stroke="#855d35" stroke-width="4"/><path d="M35 50q-4-28 25-28 29 0 25 28" fill="none" stroke="#946b3d" stroke-width="6"/><circle cx="42" cy="43" r="12" fill="#d94d40"/><circle cx="65" cy="37" r="13" fill="#79a95b"/><path d="M80 50q-6-23 13-25 14 1 6 22" fill="#c9ad5e"/><path d="M39 68h43M37 82h46" stroke="#e0b77d" stroke-width="4"/>',
  maida: '<path d="M25 72q35-15 70 0l-8 27H33z" fill="#c5a77b" stroke="#8d7658" stroke-width="3"/><path d="M29 65q30-24 62 0-23 16-62 0z" fill="#f5eedc"/><circle cx="45" cy="58" r="4" fill="#fffaf0"/><circle cx="59" cy="54" r="5" fill="#fffaf0"/><circle cx="74" cy="59" r="4" fill="#fffaf0"/>',
  "palm-oil": '<path d="M47 19h26l-3 12 9 9v52q0 8-9 8H50q-9 0-9-8V40l9-9z" fill="#d58c32" stroke="#8a5d28" stroke-width="4"/><rect x="49" y="55" width="24" height="22" rx="4" fill="#fff2cf"/><path d="M50 64h22" stroke="#ba8340" stroke-width="3"/><path d="M50 20h20" stroke="#f2c677" stroke-width="5"/>',
  "groundnut-oil": '<path d="M47 19h26l-3 12 9 9v52q0 8-9 8H50q-9 0-9-8V40l9-9z" fill="#d9a33c" stroke="#8a6a31" stroke-width="4"/><rect x="49" y="55" width="24" height="22" rx="4" fill="#fff2cf"/><path d="M50 64h22" stroke="#ba8340" stroke-width="3"/>',
  "sunflower-oil": '<path d="M47 19h26l-3 12 9 9v52q0 8-9 8H50q-9 0-9-8V40l9-9z" fill="#e6b64c" stroke="#8a6a31" stroke-width="4"/><circle cx="61" cy="66" r="10" fill="#fff2cf"/><path d="M61 56v20M51 66h20" stroke="#c18c30" stroke-width="3"/>',
  "soybean-oil": '<path d="M47 19h26l-3 12 9 9v52q0 8-9 8H50q-9 0-9-8V40l9-9z" fill="#d7ac4b" stroke="#8a6a31" stroke-width="4"/><rect x="49" y="55" width="24" height="22" rx="4" fill="#fff2cf"/>',
  rice: '<path d="M25 79q35-24 70 0l-8 22H33z" fill="#c7a16a" stroke="#8b6a42" stroke-width="3"/><path d="M33 75q27-21 54 0" fill="none" stroke="#f8f2df" stroke-width="8"/><g fill="#f8f0d8"><ellipse cx="43" cy="61" rx="4" ry="8" transform="rotate(-25 43 61)"/><ellipse cx="57" cy="55" rx="4" ry="8" transform="rotate(10 57 55)"/><ellipse cx="72" cy="61" rx="4" ry="8" transform="rotate(25 72 61)"/></g>',
  wheat: '<path d="M60 101V28" stroke="#9b7a43" stroke-width="5" stroke-linecap="round"/><g fill="#d8b15e" stroke="#9b7a43" stroke-width="2"><ellipse cx="48" cy="37" rx="7" ry="15" transform="rotate(-35 48 37)"/><ellipse cx="72" cy="34" rx="7" ry="15" transform="rotate(35 72 34)"/><ellipse cx="48" cy="57" rx="7" ry="15" transform="rotate(-35 48 57)"/><ellipse cx="72" cy="55" rx="7" ry="15" transform="rotate(35 72 55)"/></g>',
  sugar: '<path d="M24 76q36-20 72 0l-8 24H32z" fill="#c8b49a" stroke="#927d60" stroke-width="3"/><g fill="#fffaf0"><path d="M39 51l8-7 8 7-8 8zM61 44l8-7 8 7-8 8zM52 63l8-7 8 7-8 8z"/></g>',
  salt: '<path d="M24 76q36-20 72 0l-8 24H32z" fill="#c8b49a" stroke="#927d60" stroke-width="3"/><g fill="#fff"><circle cx="42" cy="57" r="4"/><circle cx="55" cy="49" r="4"/><circle cx="68" cy="58" r="4"/><circle cx="79" cy="48" r="3"/></g>',
  eggs: '<ellipse cx="43" cy="71" rx="17" ry="24" fill="#f3ead9" stroke="#c9bda5" stroke-width="3"/><ellipse cx="77" cy="69" rx="17" ry="24" fill="#fff4df" stroke="#c9bda5" stroke-width="3"/><path d="M35 58q5-7 11-4M69 55q6-6 12-2" stroke="#fff" stroke-width="4" stroke-linecap="round"/>',
  tea: '<path d="M30 72q31-19 60 0l-9 28H39z" fill="#bb8750" stroke="#815d39" stroke-width="3"/><g fill="#466c3c"><ellipse cx="43" cy="48" rx="8" ry="14" transform="rotate(-28 43 48)"/><ellipse cx="60" cy="43" rx="8" ry="14" transform="rotate(12 60 43)"/><ellipse cx="77" cy="48" rx="8" ry="14" transform="rotate(30 77 48)"/></g>',
  fish: '<path d="M20 62q27-32 65-9l16-15v49L85 73q-39 28-65-11z" fill="#6e9f9f" stroke="#3d7479" stroke-width="3"/><circle cx="46" cy="56" r="4" fill="#fff"/><circle cx="47" cy="56" r="2" fill="#263c3c"/><path d="M68 54l-8 8 9 8" fill="none" stroke="#b8d8d4" stroke-width="3"/>',
  chicken: '<path d="M30 75q-7-25 18-34 28-10 42 15 12 24-10 37-31 16-50-18z" fill="#d9b18a" stroke="#9a7557" stroke-width="3"/><path d="M71 39l8-12 8 14" fill="#d78e64"/><circle cx="83" cy="47" r="3" fill="#5b3e2f"/>',
  mutton: '<path d="M24 69q2-25 34-31 34-6 42 23 7 27-26 38-38 8-50-30z" fill="#b87569" stroke="#7d4a45" stroke-width="3"/><path d="M42 54q18-10 37 3M39 79q21-8 39 3" fill="none" stroke="#eab5a5" stroke-width="4" stroke-linecap="round"/>',
};



function produceArtSvg(name) {
  const slug = imageSlug(name);
  const art = PRODUCE_ART[slug] || PRODUCE_ART["leafy-vegetables"];
  return '<svg class="produce-art" viewBox="0 0 120 120" role="img" aria-label="' + escapeHtml(name) + ' illustration" xmlns="http://www.w3.org/2000/svg">'
    + '<ellipse cx="60" cy="105" rx="39" ry="6" fill="#322817" opacity=".12"/>'
    + art + '</svg>';
}

function produceImageMarkup(name, className = "rate-item-image") {
  const slug = imageSlug(name);
  const asset = state.produceImageManifest?.[slug];
  if (asset?.path) {
    const title = [asset.title, asset.license, asset.artist].filter(Boolean).join(" · ");
    const credit = [asset.artist || asset.credit, asset.license].filter(Boolean).join(" · ");
    return '<span class="rate-item-photo-wrap"><img class="' + className + '" src="' + escapeHtml(asset.path) + '" alt="' + escapeHtml(name) + '" title="' + escapeHtml(title) + '" loading="lazy" decoding="async"><a class="rate-item-photo-credit" href="' + escapeHtml(asset.source) + '" target="_blank" rel="noreferrer" title="' + escapeHtml(credit) + '" aria-label="Photo credit and licence">©</a></span>';
  }
  return '<span class="produce-image-fallback" role="img" aria-label="' + escapeHtml(name) + '">' + produceArtSvg(name) + '</span>';
}

function vegetableImageMarkup(item) {
  const name = String(item.displayName || item.commodity || "");
  const slug = imageSlug(name);
  const asset = state.produceImageManifest?.[slug];
  if (asset?.path) {
    const title = [asset.title, asset.license, asset.artist].filter(Boolean).join(" · ");
    const credit = [asset.artist || asset.credit, asset.license].filter(Boolean).join(" · ");
    return '<img class="vegetable-product-photo" src="' + escapeHtml(asset.path) + '" alt="' + escapeHtml(name) + '" title="' + escapeHtml(title) + '" loading="lazy" decoding="async"><a class="veg-photo-credit" href="' + escapeHtml(asset.source) + '" target="_blank" rel="noreferrer" title="' + escapeHtml(credit) + '">Photo: ' + escapeHtml(asset.artist || asset.credit || "Commons contributor") + ' · ' + escapeHtml(asset.license) + '</a>';
  }
  return '<div class="vegetable-photo-fallback" role="img" aria-label="' + escapeHtml(name) + '"><span>' + produceArtSvg(name) + '</span></div>';
}

function renderShopMarketComparison(item) {
  const shopKey = imageSlug(item.displayName || item.commodity);
  const all = state.vegetableMarketData?.items || [];
  const candidates = all.filter((row) => row.state === "Telangana" && row.district === "Hyderabad"
    && imageSlug(row.displayName || row.commodity) === shopKey);
  if (!candidates.length) {
    return '<div class="veg-market-compare is-pending"><span>Local market comparison</span><small>No matching recent market report for this vegetable.</small></div>';
  }

  const latestDate = candidates.reduce((latest, row) =>
    String(row.reportDate || "") > latest ? String(row.reportDate || "") : latest, "");
  const rows = candidates.filter((row) => row.reportDate === latestDate);
  const values = rows.map((row) => Number(row.modalPricePerKg)).filter((value) => Number.isFinite(value) && value > 0);
  if (!values.length) return "";

  const lowest = Math.min(...values);
  const highest = Math.max(...values);
  const shopPrice = Number(item.typical);
  let comparison = "Market modal reports are a reference for comparison.";
  if (shopPrice > highest) {
    comparison = "Shop listing is ₹" + (shopPrice - highest).toFixed(2) + " above the highest market modal.";
  } else if (shopPrice < lowest) {
    comparison = "Shop listing is ₹" + (lowest - shopPrice).toFixed(2) + " below the lowest market modal.";
  } else {
    comparison = "Shop listing falls within the reported market-modal range.";
  }

  const range = lowest === highest
    ? nonvegMoney(lowest, 2)
    : nonvegMoney(lowest, 2) + "–" + nonvegMoney(highest, 2);
  return '<div class="veg-market-compare">'
    + '<div><span>Local market reference</span><b>' + range + ' / kg</b></div>'
    + '<small>' + rows.length + ' market report' + (rows.length === 1 ? "" : "s")
    + ' · ' + escapeHtml(dateLabel(latestDate)) + '</small>'
    + '<p>' + escapeHtml(comparison) + '</p>'
    + '</div>';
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
    // Price cards and item-specific vector art still work when the photo manifest is offline.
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
    + '<div class="vegetable-price-main"><strong>' + nonvegMoney(item.typical, 2) + '</strong><span>/ kg</span></div>'
    + '<div class="vegetable-range"><span>Low <b>' + nonvegMoney(item.lowest, 2) + '</b></span><span>High <b>' + nonvegMoney(item.highest, 2) + '</b></span></div>'
    + renderShopMarketComparison(item)
    + '<div class="vegetable-card-foot"><span>Report ' + escapeHtml(dateLabel(item.reportDate)) + '</span><a href="' + escapeHtml(item.sourceUrl) + '" target="_blank" rel="noreferrer">Source ↗</a></div>'
    + '<button type="button" class="rate-ask-button vegetable-ask-button" data-ask-id="' + escapeHtml(askId) + '"><span aria-hidden="true">✦</span> Ask about this price</button>'
    + '</div></article>';
}

function medianNumber(values) {
  const sorted = values.map(Number).filter((value) => Number.isFinite(value)).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : Number(((sorted[middle - 1] + sorted[middle]) / 2).toFixed(2));
}

function marketCommodityKey(row) {
  return String(row.displayName || row.commodity || "")
    .trim()
    .replace(/\s+/g, " ")
    .toLocaleLowerCase("en-IN");
}

function groupMarketRowsByCommodity(rows) {
  const latestByCommodity = new Map();
  for (const row of rows) {
    const key = marketCommodityKey(row);
    const current = latestByCommodity.get(key) || "";
    if (String(row.reportDate || "") > current) latestByCommodity.set(key, String(row.reportDate || ""));
  }

  const currentRows = rows.filter((row) => {
    const key = marketCommodityKey(row);
    return String(row.reportDate || "") === latestByCommodity.get(key);
  });
  const groups = new Map();
  for (const row of currentRows) {
    const key = marketCommodityKey(row);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }

  return [...groups.values()].map((group) => {
    const sorted = [...group].sort((a, b) => Number(a.modalPricePerKg) - Number(b.modalPricePerKg));
    const representative = sorted[Math.floor(sorted.length / 2)];
    const byMarket = new Map();
    for (const row of group) {
      if (!byMarket.has(row.market)) byMarket.set(row.market, []);
      byMarket.get(row.market).push(row);
    }
    const marketBreakdown = [...byMarket.entries()]
      .map(([market, reports]) => ({
        market,
        reportCount: reports.length,
        modalPricePerKg: medianNumber(reports.map((row) => row.modalPricePerKg)),
      }))
      .sort((a, b) => a.market.localeCompare(b.market, "en-IN"));
    const marketModalValues = marketBreakdown.map((entry) => Number(entry.modalPricePerKg));
    const marketMedian = medianNumber(marketModalValues);
    const marketModalLow = Math.min(...marketModalValues);
    const marketModalHigh = Math.max(...marketModalValues);
    const marketNames = marketBreakdown.map((entry) => entry.market);
    const marketText = marketBreakdown.map((entry) =>
      entry.market + " ₹" + Number(entry.modalPricePerKg).toFixed(2) + "/kg"
    ).join("; ");
    const locationSummary = "Across " + marketBreakdown.length + " market" + (marketBreakdown.length === 1 ? "" : "s")
      + " in " + representative.district + ", " + representative.state + " on " + representative.reportDate
      + ": " + marketText + ". Reported modal values ranged ₹" + marketModalLow.toFixed(2)
      + "–₹" + marketModalHigh.toFixed(2) + " per kg across " + group.length + " report rows.";
    return {
      ...representative,
      modalPricePerKg: marketMedian,
      minPricePerKg: Math.min(...group.map((row) => Number(row.minPricePerKg)).filter((value) => Number.isFinite(value))),
      maxPricePerKg: Math.max(...group.map((row) => Number(row.maxPricePerKg)).filter((value) => Number.isFinite(value))),
      marketCount: marketBreakdown.length,
      reportCount: group.length,
      marketBreakdown,
      marketNames,
      marketReportIds: group.map((row) => row.id),
      locationSummary,
    };
  }).sort((a, b) => String(a.displayName || a.commodity).localeCompare(String(b.displayName || b.commodity), "en-IN"));
}

function renderVegetableMarketCard(item, index) {
  const askId = "rythu-market-" + item.slug + "-" + index;
  state.assistantItems[askId] = {
    ...item,
    id: item.id,
    sourceKind: "agmarknet-market",
    displayUnit: "kg",
    price: item.modalPricePerKg,
  };
  const marketCount = Number(item.marketCount || 1);
  const reportCount = Number(item.reportCount || 1);
  const marketDetails = (item.marketBreakdown || []).map((entry) =>
    escapeHtml(entry.market.replace(/^RYTHU BAZAR\s*/i, ""))
      + " " + nonvegMoney(entry.modalPricePerKg, 2) + "/kg"
  ).join(" · ");
  const marketHeading = marketCount === 1
    ? (item.marketBreakdown?.[0]?.market || item.market)
    : marketCount + " local markets";
  const rateLabel = marketCount > 1 || reportCount > 1 ? "Median modal" : "Modal rate";
  return '<article class="vegetable-price-card market-report-card">'
    + '<div class="vegetable-photo-wrap">' + vegetableImageMarkup(item)
    + '<span class="vegetable-photo-tag market-photo-tag">MARKET REPORT</span></div>'
    + '<div class="vegetable-card-body">'
    + '<div class="vegetable-card-title"><h3>' + escapeHtml(item.displayName || item.commodity) + '</h3><span>' + rateLabel + '</span></div>'
    + '<div class="vegetable-price-main"><strong>' + nonvegMoney(item.modalPricePerKg, 2) + '</strong><span>/ kg</span></div>'
    + '<div class="market-price-kind">Latest reported modal rate · ' + marketCount + ' market' + (marketCount === 1 ? "" : "s") + ' · ' + reportCount + ' report' + (reportCount === 1 ? "" : "s") + '</div>'
    + '<div class="vegetable-range"><span>Reported low <b>' + nonvegMoney(item.minPricePerKg, 2) + '</b></span><span>Reported high <b>' + nonvegMoney(item.maxPricePerKg, 2) + '</b></span></div>'
    + '<div class="market-card-location"><b>' + escapeHtml(marketHeading) + '</b><small>' + escapeHtml(marketDetails || (item.district + ", " + item.state)) + '</small></div>'
    + '<div class="vegetable-card-foot"><span>Report ' + escapeHtml(dateLabel(item.reportDate)) + '</span><a href="' + escapeHtml(item.sourceUrl) + '" target="_blank" rel="noreferrer">Official source ↗</a></div>'
    + '<button type="button" class="rate-ask-button vegetable-ask-button" data-ask-id="' + escapeHtml(askId) + '"><span aria-hidden="true">✦</span> Ask about this market price</button>'
    + '</div></article>';
}

function selectedLocationLabel() {
  const district = String(state.priceLocationDistrict || "").trim();
  return district ? district + ", " + state.priceLocationState : state.priceLocationState;
}

function matchesSelectedDistrict(value, selected) {
  const query = String(selected || "").trim().toLocaleLowerCase("en-IN");
  if (!query) return true;
  const name = String(value || "").trim().toLocaleLowerCase("en-IN");
  if (["bangalore", "bengaluru", "bengaluru urban"].includes(query)) {
    return name === "bengaluru" || name === "bangalore" || name === "bengaluru urban";
  }
  if (["mysore", "mysuru"].includes(query)) return name === "mysuru" || name === "mysore";
  return name === query;
}

function getSelectedMarketRows() {
  const rows = state.vegetableMarketData?.items || [];
  return rows.filter((item) =>
    item.state === state.priceLocationState
    && matchesSelectedDistrict(item.district, state.priceLocationDistrict)
  );
}

function renderVegetableMarketRates() {
  const container = $("vegetableCards");
  if (!container) return;
  const dataset = state.vegetableMarketData;
  const allRows = getSelectedMarketRows();
  const query = String(state.vegetableSearch || "").trim().toLocaleLowerCase("en-IN");
  const marketFilter = $("vegetableMarketFilter");
  const marketFilterWrap = marketFilter?.closest(".veg-market-filter");
  if (marketFilterWrap) marketFilterWrap.classList.toggle("is-visible", state.vegetableView === "market");

  if (marketFilter) {
    const marketNames = [...new Set(allRows.map((item) => item.market).filter(Boolean))]
      .sort((a, b) => a.localeCompare(b, "en-IN"));
    const signature = marketNames.join("|");
    if (marketFilter.dataset.marketOptions !== signature) {
      marketFilter.innerHTML = '<option value="">All markets in this location</option>'
        + marketNames.map((market) => '<option value="' + escapeHtml(market) + '">' + escapeHtml(market) + '</option>').join("");
      marketFilter.dataset.marketOptions = signature;
    }
    marketFilter.value = marketNames.includes(state.vegetableMarketFilter) ? state.vegetableMarketFilter : "";
    state.vegetableMarketFilter = marketFilter.value;
  }

  if (state.vegetableMarketLoading && !dataset) {
    $("vegetableUpdated").textContent = "Loading the nationwide market snapshot…";
    container.innerHTML = '<div class="daily-loading">Loading current market reports for India…</div>';
    return;
  }
  if (!dataset || !allRows.length) {
    $("vegetableUpdated").textContent = "No current market reports for " + selectedLocationLabel();
    const districtText = state.priceLocationDistrict
      ? "No recent vegetable market report was found for " + selectedLocationLabel() + "."
      : "No recent vegetable market report was found in " + state.priceLocationState + ".";
    container.innerHTML = '<div class="daily-empty">' + escapeHtml(districtText)
      + ' Daily Basket will not borrow a price from another city or show a national average as a local quote. '
      + '<a href="https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi" target="_blank" rel="noreferrer">Open the official market dataset</a>.</div>';
    return;
  }

  const latestDate = allRows.reduce((latest, item) =>
    item.reportDate > latest ? item.reportDate : latest, "");
  const filteredRows = allRows.filter((item) => {
    if (state.vegetableMarketFilter && item.market !== state.vegetableMarketFilter) return false;
    if (!query) return true;
    return [
      item.displayName, item.commodity, item.market, item.district, item.state, item.variety,
    ].join(" ").toLocaleLowerCase("en-IN").includes(query);
  });
  const grouped = groupMarketRowsByCommodity(filteredRows);
  const totalVegetables = groupMarketRowsByCommodity(allRows).length;

  const stale = dataset.status === "stale";
  $("vegetableUpdated").textContent = (stale ? "Last published snapshot" : "Source snapshot")
    + " " + (dataset.updatedTime || dateLabel(dataset.updatedAt))
    + " · " + selectedLocationLabel()
    + " · Report " + dateLabel(latestDate)
    + " · " + grouped.length + " of " + totalVegetables + " vegetables"
    + (state.vegetableMarketFilter ? " · " + state.vegetableMarketFilter : " · market reports combined by vegetable")
    + (stale ? " · Snapshot is old" : "");
  container.innerHTML = grouped.length
    ? grouped.map(renderVegetableMarketCard).join("")
    : '<div class="daily-empty">No current market quote matches "' + escapeHtml(query) + '" in '
      + escapeHtml(selectedLocationLabel()) + '.</div>';
}

function renderVegetableRates() {
  const container = $("vegetableCards");
  if (!container) return;
  const shopsTab = $("vegetableShopsTab");
  const marketTab = $("vegetableMarketTab");
  const localRetailAvailable = state.priceLocationState === "Telangana"
    && String(state.priceLocationDistrict || "").trim().toLowerCase() === "hyderabad";
  if (shopsTab) shopsTab.hidden = !localRetailAvailable;
  if (!localRetailAvailable && state.vegetableView === "shops") state.vegetableView = "market";
  if (shopsTab) {
    shopsTab.classList.toggle("active", state.vegetableView === "shops");
    shopsTab.setAttribute("aria-pressed", state.vegetableView === "shops" ? "true" : "false");
  }
  if (marketTab) {
    marketTab.classList.toggle("active", state.vegetableView === "market");
    marketTab.setAttribute("aria-pressed", state.vegetableView === "market" ? "true" : "false");
  }
  const marketCount = $("vegetableMarketCount");
  if (marketCount) {
    const count = groupMarketRowsByCommodity(getSelectedMarketRows()).length;
    marketCount.textContent = count ? "(" + count + " vegetables)" : "";
  }

  if (state.vegetableView === "market") {
    renderVegetableMarketRates();
    return;
  }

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

  const shopFreshness = state.nonvegData?.vegetableRateStatus === "stale" || dataset.status === "stale"
    ? "Last successful shop report"
    : "Hood shop listings updated";
  $("vegetableUpdated").textContent = shopFreshness + " " + (dataset.updatedTime || "today")
    + " · Report " + dateLabel(dataset.reportDate) + " · " + filtered.length + " of " + rows.length + " items"
    + (shopFreshness.startsWith("Last successful") ? " · Refresh unavailable" : "");
  container.innerHTML = filtered.length
    ? filtered.map(renderVegetableCard).join("")
    : '<div class="daily-empty">No vegetable matches "' + escapeHtml(query) + '". Try onion, tomato or beans.</div>';
}

function renderPriceLocationControls(dataset = state.vegetableMarketData) {
  const stateSelect = $("priceLocationState");
  const districtInput = $("priceLocationDistrict");
  const districtList = $("priceLocationDistrictOptions");
  const summary = $("priceLocationSummary");
  if (!stateSelect || !districtInput || !districtList) return;

  const availableStates = dataset?.locations?.states || [];
  const stateOptions = [...new Set([
    ...availableStates,
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa",
    "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal", "Andaman and Nicobar Islands",
    "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi",
    "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry",
  ])].sort((a, b) => a.localeCompare(b, "en-IN"));

  const signature = stateOptions.join("|");
  if (stateSelect.dataset.stateOptions !== signature) {
    stateSelect.innerHTML = stateOptions.map((name) =>
      '<option value="' + escapeHtml(name) + '">' + escapeHtml(name) + '</option>'
    ).join("");
    stateSelect.dataset.stateOptions = signature;
  }
  if (!stateOptions.includes(state.priceLocationState)) state.priceLocationState = "Telangana";
  stateSelect.value = state.priceLocationState;

  const districts = dataset?.locations?.districtsByState?.[state.priceLocationState] || [];
  districtList.innerHTML = districts.map((name) =>
    '<option value="' + escapeHtml(name) + '"></option>'
  ).join("");
  districtInput.value = state.priceLocationDistrict || "";
  districtInput.placeholder = districts.length
    ? "Choose or type a city / district"
    : "Type a city or district";
  if (summary) {
    const local = state.priceLocationState === "Telangana"
      && String(state.priceLocationDistrict || "").trim().toLowerCase() === "hyderabad";
    const districtMessage = state.priceLocationDistrict
      ? state.priceLocationDistrict + ", " + state.priceLocationState
      : "all reported districts in " + state.priceLocationState;
    const localMessage = local
      ? "Hyderabad shop listings are also available."
      : "Showing only market reports published for this location.";
    summary.textContent = "Selected location · " + districtMessage + ". " + localMessage;
  }
}

function savePriceLocation() {
  try {
    localStorage.setItem("rateora_price_location_v1", JSON.stringify({
      state: state.priceLocationState,
      district: state.priceLocationDistrict,
    }));
  } catch (_error) {}
}

function initPriceLocationSelector() {
  try {
    const saved = JSON.parse(localStorage.getItem("rateora_price_location_v1") || "null");
    if (saved && typeof saved === "object") {
      if (typeof saved.state === "string" && saved.state.trim()) state.priceLocationState = saved.state;
      if (typeof saved.district === "string") state.priceLocationDistrict = saved.district;
    }
  } catch (_error) {}

  const stateSelect = $("priceLocationState");
  const districtInput = $("priceLocationDistrict");
  stateSelect.addEventListener("change", () => {
    state.priceLocationState = stateSelect.value;
    state.priceLocationDistrict = "";
    state.vegetableMarketFilter = "";
    state.vegetableView = "market";
    savePriceLocation();
    renderPriceLocationControls();
    loadVegetableMarketRates();
  });
  districtInput.addEventListener("input", () => {
    state.priceLocationDistrict = districtInput.value.trim();
    state.vegetableMarketFilter = "";
    const hasHyderabadShopFeed = state.priceLocationState === "Telangana"
      && state.priceLocationDistrict.toLowerCase() === "hyderabad";
    state.vegetableView = hasHyderabadShopFeed ? "shops" : "market";
    savePriceLocation();
    renderVegetableRates();
  });
}

let marketRequestSequence = 0;
async function loadVegetableMarketRates(forceRefresh = false) {
  const sequence = ++marketRequestSequence;
  const selectedState = state.priceLocationState;
  const previousGoodData = state.vegetableMarketData?.selectedState === selectedState ? state.vegetableMarketData : null;
  if (!previousGoodData) state.vegetableMarketData = null;
  state.vegetableMarketLoading = true;
  renderVegetableRates();
  try {
    const params = new URLSearchParams({ state: selectedState });
    if (forceRefresh) params.set("refresh", "1");
    const response = await fetch("/api/vegetable-market?" + params, { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data?.error || "The official market report is temporarily unavailable.");
    if (sequence !== marketRequestSequence) return;
    state.vegetableMarketData = data;
    state.vegetableMarketError = null;
    renderPriceLocationControls(data);
  } catch (error) {
    if (sequence !== marketRequestSequence) return;
    state.vegetableMarketError = error?.message || "The official market report is unavailable.";
    state.vegetableMarketData = previousGoodData
      ? { ...previousGoodData, status: "stale" }
      : null;
  } finally {
    if (sequence === marketRequestSequence) {
      state.vegetableMarketLoading = false;
      renderVegetableRates();
    }
  }
}

async function refreshVegetablePrices() {
  if (state.vegetableRefreshBusy) return;
  state.vegetableRefreshBusy = true;
  const button = $("refreshVegetablePrices");
  const previousMarkup = button.innerHTML;
  button.disabled = true;
  button.classList.add("is-refreshing");
  button.innerHTML = '<span aria-hidden="true">↻</span> Checking snapshot…';
  $("vegetableUpdated").textContent = "Loading the latest published market snapshot…";

  const localRetailAvailable = state.priceLocationState === "Telangana"
    && String(state.priceLocationDistrict || "").trim().toLowerCase() === "hyderabad";
  const shopRequest = localRetailAvailable
    ? (async () => {
        const response = await fetch("/api/nonveg?refresh=1", { cache: "no-store" });
        const data = await response.json();
        if (!response.ok || data?.status !== "ok") {
          throw new Error(data?.message || "The Hyderabad local-shop publisher did not return a fresh report.");
        }
        state.nonvegData = data;
        renderHoodRates();
        renderVegetableRates();
        renderNonvegRates();
        return data;
      })()
    : Promise.resolve(null);

  const marketRequest = loadVegetableMarketRates(true);
  const results = await Promise.allSettled([shopRequest, marketRequest]);
  const failures = results.filter((item) => item.status === "rejected");
  if (
    failures.length
    || state.vegetableMarketError
    || state.nonvegData?.vegetableRateStatus === "stale"
  ) {
    $("vegetableUpdated").textContent = "Some sources could not refresh. Existing dated reports remain labelled with their original dates.";
  } else {
    const shopDate = state.nonvegData?.vegetableRates?.reportDate || "";
    const marketDate = state.vegetableMarketData?.reportDate || "";
    $("vegetableUpdated").textContent = "Refresh complete · Shop " + dateLabel(shopDate)
      + " · Market " + dateLabel(marketDate);
  }

  state.vegetableRefreshBusy = false;
  button.disabled = false;
  button.classList.remove("is-refreshing");
  button.innerHTML = previousMarkup;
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
  const isEgg = item.category === "eggs";
  const divisor = isEgg ? 12 : 1;
  const unit = isEgg ? "egg" : "kg";
  const displayValue = (value) => Number(value / divisor);
  const typical = nonvegMoney(displayValue(item.typical), 2);
  const low = nonvegMoney(displayValue(item.lowest), 2);
  const high = nonvegMoney(displayValue(item.highest), 2);
  const shops = Array.isArray(item.shops) ? item.shops : [];
  const renderShop = (shop) => {
    const rate = isEgg
      ? nonvegMoney(shop.price, 0) + " / dozen · " + nonvegMoney(shop.price / 12, 2) + " each"
      : nonvegMoney(shop.price, 0) + " / kg";
    const pack = shop.packPrice != null && shop.packDescription
      ? '<small class="hood-shop-pack">' + nonvegMoney(shop.packPrice, 0) + ' for ' + escapeHtml(shop.packDescription) + '</small>'
      : "";
    return '<li class="hood-shop-row"><div class="hood-shop-info"><a href="' + escapeHtml(shop.storeUrl) + '" target="_blank" rel="noreferrer">'
      + escapeHtml(shop.name) + ' <span aria-hidden="true">↗</span></a><small>'
      + escapeHtml([shop.area, shop.productDescription].filter(Boolean).join(" · ")) + '</small></div>'
      + '<div class="hood-shop-price"><b>' + rate + '</b>' + pack + '</div></li>';
  };
  const visibleShops = shops.slice(0, 3);
  const remainingShops = shops.slice(3);
  const moreShops = remainingShops.length
    ? '<details class="hood-more-shops"><summary>See ' + remainingShops.length + ' more shop prices</summary>'
      + '<ul class="hood-shop-list">' + remainingShops.map(renderShop).join("") + '</ul></details>'
    : "";
  const stale = item.status === "stale";
  return '<article class="nonveg-rate-card hood-retail-card">'
    + '<div class="nonveg-card-top"><div class="nonveg-product"><span class="nonveg-product-icon" aria-hidden="true">'
    + (isEgg ? "🥚" : item.category === "chicken" ? "🍗" : "🍖")
    + '</span><div><b>' + escapeHtml(item.commodity) + '</b><small>Hyderabad · ' + escapeHtml(item.shopCount) + ' named shops</small></div></div>'
    + '<span class="hood-retail-pill">SHOP PRICE</span></div>'
    + '<div class="hood-price-main"><strong>' + typical + '</strong><span>/ ' + unit + (isEgg ? " · typical" : "") + '</span></div>'
    + (isEgg ? '<p class="hood-unit-note">Typical shop listing: ' + nonvegMoney(item.typical, 0) + ' per dozen</p>' : "")
    + '<div class="hood-price-range"><span>Low <b>' + low + '</b></span><span>High <b>' + high + '</b></span></div>'
    + '<div class="hood-shop-section"><div class="hood-shop-section-title">Actual shop listings <span>' + shops.length + ' shops</span></div>'
    + '<ul class="hood-shop-list">' + visibleShops.map(renderShop).join("") + '</ul>' + moreShops + '</div>'
    + '<p class="nonveg-meaning">' + escapeHtml(item.rateMeaning) + '</p>'
    + '<div class="nonveg-card-footer"><span>' + (stale ? "Last successful listing · " : "Shop listings · ")
    + '<b>' + escapeHtml(dateLabel(item.reportDate)) + '</b>'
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
  if (state.nonvegCity !== "Hyderabad") {
    container.innerHTML = '<div class="daily-empty">Named shop listings are currently available for Hyderabad only. Daily Basket will not substitute another city\'s shop prices. <a href="https://thehoodapp.in/price" target="_blank" rel="noreferrer">Open Hood prices</a>.</div>';
    $("hoodUpdated").textContent = "No verified shop feed for " + state.nonvegCity;
    return;
  }
  if (!rows.length) {
    container.innerHTML = '<div class="daily-empty">Named local shop prices are temporarily unavailable. <a href="https://thehoodapp.in/price" target="_blank" rel="noreferrer">Open Hood prices</a>.</div>';
    $("hoodUpdated").textContent = "Shop price source unavailable";
    return;
  }
  const latest = rows.reduce((max, item) => String(item.reportDate || "") > max ? String(item.reportDate) : max, "");
  const updateTimes = [...new Set(rows.map((item) => item.updatedTime).filter(Boolean))];
  $("hoodUpdated").textContent = rows.length + " product listings · " + dateLabel(latest)
    + (updateTimes.length ? " · latest source update " + updateTimes[0] : "");
  const featuredNames = new Set([
    "white eggs (farm)",
    "chicken curry cut (skinless)",
    "chicken boneless",
    "whole chicken (with skin)",
    "whole chicken (skinless)",
    "mutton curry cut",
    "mutton boneless",
  ]);
  const featured = rows.filter((item) => featuredNames.has(String(item.commodity).toLowerCase()));
  const additional = rows.filter((item) => !featuredNames.has(String(item.commodity).toLowerCase()));
  const moreProducts = additional.length
    ? '<details class="hood-extra-products"><summary>More chicken cuts and meat options · ' + additional.length + ' products</summary>'
      + '<div class="hood-extra-grid">' + additional.map(renderHoodRateCard).join("") + '</div></details>'
    : "";
  container.innerHTML = featured.map(renderHoodRateCard).join("") + moreProducts;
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
    ? "Wholesale / live-bird trade reference " + dateLabel(data.provider.reportDate) + updated
      + " · not shop prices"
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
  label.textContent = role === "assistant" ? "Price assistant" : "YOU";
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

function openLocationPriceAssistant() {
  state.assistantItem = null;
  state.assistantLocation = {
    state: state.priceLocationState,
    district: state.priceLocationDistrict || "",
  };
  state.assistantHistory = [];
  state.assistantBusy = false;
  $("priceAiTitle").textContent = "Ask about a live food price";
  $("priceAiContext").innerHTML = '<div class="ai-context-name"><b>Selected market location</b><span>'
    + escapeHtml(selectedLocationLabel()) + '</span></div>'
    + '<div class="ai-context-meta"><span>Daily market snapshot · report dates shown in the answer</span>'
    + '<span>The AI uses only matching location reports.</span></div>';
  $("priceAiMessages").replaceChildren();
  addAssistantMessage("assistant", "Ask for a food price in " + selectedLocationLabel()
    + ". For example: “What is the tomato market price today?” I’ll use the newest matching market reports and tell you when a local report is unavailable.");
  $("priceAiStatus").textContent = state.aiAuthReady
    ? "Location-aware market search · Gemini explanation when available"
    : "Location-aware market search · evidence-based answer";
  $("priceAiInput").value = "";
  if (!$("priceAiDialog").open) $("priceAiDialog").showModal();
  window.setTimeout(() => $("priceAiInput").focus(), 80);
}

function openPriceAssistant(item) {
  if (!item) return;
  state.assistantItem = item;
  state.assistantLocation = null;
  state.assistantHistory = [];
  state.assistantBusy = false;
  const dialog = $("priceAiDialog");
  const isPoultry = item.sourceKind === "poultry";
  const isHood = item.sourceKind === "hood";
  const isHoodVegetable = item.sourceKind === "hood-vegetable";
  const isAgmarknetMarket = ["agmarknet-rbz", "agmarknet-market"].includes(item.sourceKind);
  const isLocalShop = isHood || isHoodVegetable;
  const isExternalPrice = isPoultry || isLocalShop || isAgmarknetMarket;
  const price = isPoultry ? item.price : isHood ? item.typical : isHoodVegetable ? item.typical : isAgmarknetMarket ? item.modalPricePerKg : item.latest_price;
  const unit = isAgmarknetMarket ? "kg" : isPoultry ? item.displayUnit : isLocalShop ? item.displayUnit : shortUnit(item.base_unit);
  const reportDate = isExternalPrice ? item.reportDate : item.latest_date;
  const meaning = isExternalPrice ? item.rateMeaning : "Published national average; not a quote from every local shop.";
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

function addAnswerFeedback(message, result) {
  if (!state.feedbackReady || !globalThis.crypto?.randomUUID) return;
  const voteId = crypto.randomUUID();
  const mode = result.aiAvailable ? "ai" : result.mode === "historical_analysis" ? "history" : "evidence";
  const group = document.createElement("div");
  group.className = "ai-feedback";
  group.setAttribute("aria-label","Optional answer feedback");
  const status = document.createElement("span");
  status.setAttribute("role","status");
  const choices = [["helpful","Helpful"],["not_helpful","Not helpful"],["unsupported_cause","Unsupported explanation"]];
  const buttons = choices.map(([rating,label])=>{
    const b=document.createElement("button");b.type="button";b.textContent=label;
    b.addEventListener("click",async()=>{
      buttons.forEach(x=>x.disabled=true);
      try {
        const response=await fetch("/api/feedback",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({vote_id:voteId,mode,rating})});
        if(!response.ok) throw Error("Feedback unavailable");
        const data=await response.json();
        if(!["recorded","duplicate"].includes(data.status)) throw Error("Feedback unavailable");
        status.textContent="Feedback received. Thank you.";
      } catch {
        status.textContent="Feedback could not be saved. Try again later.";
        buttons.forEach(x=>x.disabled=false);
      }
    });
    group.append(b); return b;
  });
  group.append(status);
  message.append(group);
}


async function sendPriceQuestion(question) {
  const textValue = String(question || "").trim();
  if (!textValue || (!state.assistantItem && !state.assistantLocation) || state.assistantBusy) return;
  state.assistantBusy = true;
  $("priceAiSend").disabled = true;
  $("priceAiInput").disabled = true;
  addAssistantMessage("user", textValue);
  state.assistantHistory.push({ role: "user", content: textValue });
  const pending = addAssistantMessage("assistant", "Checking the dated price evidence…");
  pending.classList.add("is-pending");
  $("priceAiStatus").textContent = "Checking source evidence";
  try {
    let localResult = null;
    if (state.assistantItem?.sourceKind === "produce" && state.dailyHistory?.length) {
      const {movementIntent, historicalAnswer} = await import("/lib/history-answer.js?v=2");
      if (movementIntent(textValue)) {
        const days = /\b(year|1y)\b/i.test(textValue)?365:/\b(90|3 months)\b/i.test(textValue)?90:/\b(week|7 days)\b/i.test(textValue)?7:30;
        const history = historicalAnswer(state.dailyHistory,state.assistantItem,days);
        if (history) localResult = {...history,mode:"historical_analysis",aiAvailable:false,sources:[{label:state.assistantItem.source,url:"https://consumeraffairs.gov.in/pages/price-monitoring-division"}]};
      }
    }
    const response = localResult ? null : await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item: state.assistantItem,
        location: state.assistantLocation || {
          state: state.priceLocationState,
          district: state.priceLocationDistrict || "",
        },
        question: textValue,
        history: state.assistantHistory.slice(0, -1).slice(-6),
      }),
    });
    const result = localResult || await response.json();
    if (response && !response.ok) throw new Error(result?.error || "The explanation could not be loaded.");
    pending.remove();
    const answer = result.answer || result.explanation || "The available reports do not provide enough evidence to answer that yet.";
    const verificationRequired = result.gatewayError === "customer_verification_required";
    if (verificationRequired) {
      const activation = "\n\nThe model provider requires account verification. No payment or subscription has been activated. Check the evidence-based answer for now.";
      addAssistantMessage("assistant", answer + activation, [
        ...(result.sources || []),
        { label: "Open Vercel AI Gateway", url: "https://vercel.com/ai-gateway" },
        { label: "Vercel AI Gateway pricing and free credits", url: "https://vercel.com/docs/ai-gateway/pricing" },
      ]);
      $("priceAiStatus").textContent = "AI paused - Vercel account verification needed";
    } else {
      const message = addAssistantMessage("assistant", answer, result.sources || []);
      if (result.chart?.points?.length > 1) {
        const points = result.chart.points;
        const values = points.map(p=>Number(p.price));
        const lo=Math.min(...values), hi=Math.max(...values), span=hi-lo||1;
        const start=Date.parse(points[0].date), duration=Date.parse(points.at(-1).date)-start||1;
        const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
        svg.setAttribute("viewBox","0 0 320 140"); svg.setAttribute("width","100%"); svg.setAttribute("role","img"); svg.setAttribute("aria-label","Historical reported prices");
        const line=document.createElementNS(svg.namespaceURI,"polyline");
        line.setAttribute("points",points.map((p,i)=>`${12+296*(Date.parse(p.date)-start)/duration},${120-100*(values[i]-lo)/span}`).join(" "));
        line.setAttribute("fill","none"); line.setAttribute("stroke","currentColor"); line.setAttribute("stroke-width","2"); svg.append(line);
        const caption=document.createElement("small"); caption.textContent=`${points[0].date} to ${points.at(-1).date} | Rs ${lo} to ${hi}/${result.chart.unit} | ${points.length} reported dates`;
        message.append(svg,caption);
      }
      addAnswerFeedback(message, result);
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
  if (!["auto", "auto-weather"].includes($("themeMode").value)) return;
  const fallback = localTimeTheme();
  if ($("themeMode").value === "auto") { cachedWeather = null; setTheme(fallback, "Auto - local time"); return; }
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
  if ($("themeMode").value === "auto-weather") setTheme(theme, "Auto · " + weatherText);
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
    if (!document.hidden && ["auto", "auto-weather"].includes($("themeMode").value)) resolveAutomaticTheme();
  }, 90 * 60 * 1000);
}

function initTheme() {
  const select = $("themeMode");
  let stored = "auto";
  try { stored = localStorage.getItem("rateora_theme_mode") || localStorage.getItem("pricepath_theme_mode") || "auto"; } catch (_error) {}
  if (!["auto", "auto-weather", "light", "dark"].includes(stored)) stored = "auto";
  select.value = stored;
  select.addEventListener("change", () => {
    try { localStorage.setItem("rateora_theme_mode", select.value); } catch (_error) {}
    applyThemePreference();
  });
  applyThemePreference();
}

$("refreshVegetablePrices").addEventListener("click", refreshVegetablePrices);
$("livePriceAskForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const question = $("livePriceQuestion").value.trim();
  if (!question) return;
  $("livePriceQuestion").value = "";
  openLocationPriceAssistant();
  sendPriceQuestion(question);
});

$("vegetableMarketFilter").addEventListener("change", (event) => {
  state.vegetableMarketFilter = event.target.value || "";
  renderVegetableRates();
});

$("vegetableShopsTab").addEventListener("click", () => {
  state.vegetableView = "shops";
  renderVegetableRates();
});
$("vegetableMarketTab").addEventListener("click", () => {
  state.vegetableView = "market";
  renderVegetableRates();
});

$("vegetableSearch").addEventListener("input", (event) => {
  state.vegetableSearch = event.target.value || "";
  renderVegetableRates();
});

$("nonvegCity").addEventListener("change", (event) => {
  state.nonvegCity = event.target.value;
  renderNonvegRates();
});

initTheme();
initPriceLocationSelector();
initPriceAssistant();
initHouseholdBasket();
loadNonvegRates();
loadVegetableMarketRates();

loadProduceImageManifest(); // load credited product photos

const offlineNotice = document.getElementById("offlineNotice");
function updateConnectionNotice() {
  if (offlineNotice) offlineNotice.hidden = navigator.onLine;
}
window.addEventListener("online", updateConnectionNotice);
window.addEventListener("offline", updateConnectionNotice);
updateConnectionNotice();
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/sw.js").catch(() => {
    // Online app remains usable if the optional offline fallback cannot install.
  });
}
