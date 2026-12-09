const state = {
  api: "",
  source: "observed",
  commodity: "",
  unit: "",
  rows: [],
  activeSync: null,
};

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
  if (!state.api) throw new Error("PRICEPATH_API_BASE_URL is not configured in Vercel.");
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
  $("priceRows").innerHTML = rows.slice(0, 30).map((row) => {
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
      ? "These CEDA modal prices are shown in the provider's returned values. The API response does not specify the unit, so PRICEPATH does not convert or combine them with ₹/kg series."
      : mandi
        ? "The green wholesale, terracotta retail and ochre mandi lines describe different points in the chain. Mandi observations are upstream market prices; they are not the same shops or dates as national retail snapshots."
        : "Each line is a separate source and geography. A gap means that source did not report an observation for that date; PRICEPATH does not interpolate or fill missing days.")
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
    metrics(health, stats, alerts);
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

(async () => {
  try {
    await config();
    await refresh();
  } catch (error) {
    apiState("Configuration error", "error");
    notice(error.message, "warning");
  }
})();
