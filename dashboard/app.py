from __future__ import annotations

import json
import os
import time
from datetime import date

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="PRICEPATH India", page_icon="📉", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.3rem; padding-bottom: 2rem; max-width: 1500px;}
[data-testid="stMetric"] {background: rgba(127,127,127,0.08); border: 1px solid rgba(127,127,127,0.16); padding: 12px 14px; border-radius: 12px;}
.small-note {font-size: 0.85rem; color: #777;}
</style>
""", unsafe_allow_html=True)


def api_get(path: str, params: dict | None = None):
    response = requests.get(f"{API_URL}{path}", params=params, timeout=15)
    response.raise_for_status()
    return response.json()


def api_post(path: str, payload: dict | None = None):
    response = requests.post(f"{API_URL}{path}", json=payload, timeout=90, headers={"x-pricepath-write-token": os.getenv("API_WRITE_TOKEN", "")} if path == "/demo/event" and os.getenv("API_WRITE_TOKEN") else None)
    response.raise_for_status()
    return response.json()


def api_patch(path: str, payload: dict):
    response = requests.patch(f"{API_URL}{path}", json=payload, timeout=15, headers={"x-pricepath-write-token": os.getenv("API_WRITE_TOKEN", "")} if os.getenv("API_WRITE_TOKEN") else None)
    response.raise_for_status()
    return response.json()


st.title("PRICEPATH India")
st.caption("Price transmission · price persistence · household affordability intelligence")
st_autorefresh(interval=15000, key="pricepath_auto_refresh")
st.info(
    "PRICEPATH separates observed public data from synthetic demo data. A retail–wholesale price gap is "
    "not automatically a retailer's profit margin, and a price correlation does not prove causation."
)

try:
    health = api_get("/health")
except requests.RequestException:
    st.error("The PRICEPATH API is not running. Start the project with start.ps1 or docker compose up --build.")
    st.stop()

with st.sidebar:
    st.header("Controls")
    source_label = st.radio("Data view", ["All data", "Observed public data", "Simulated demo data"], index=1)
    source_mode = {"All data": "all", "Observed public data": "observed", "Simulated demo data": "simulated"}[source_label]
    st.caption("Public data refreshes according to the source's publishing cadence. It is not tick-by-tick market data.")
    if st.button("Sync official public sources", use_container_width=True):
        with st.spinner("Fetching Department of Consumer Affairs and AGMARKNET data..."):
            try:
                result = api_post("/sync")
                st.session_state["last_sync"] = result
            except requests.RequestException as exc:
                st.error(f"Sync request failed: {exc}")
    if st.button("Trigger simulated price shock", use_container_width=True):
        try:
            result = api_post("/demo/event", {"commodity": "Onion", "shock_pct": 0.25})
            st.session_state["demo_event"] = result
            st.success("Synthetic onion shock inserted. It is labelled SIMULATED.")
        except requests.RequestException as exc:
            st.error(str(exc))
    if st.button("Refresh dashboard", use_container_width=True):
        st.rerun()

try:
    filters = api_get("/filters")
    summaries = api_get("/analytics/series", {"source": source_mode})
    alerts = api_get("/alerts", {"limit": 100})
    actions = api_get("/actions", {"limit": 100})
    runs = api_get("/sources/runs", {"limit": 20})
    metrics = api_get("/metrics")
    coverage = api_get("/analytics/coverage")
    matchability = api_get("/analytics/matchability")
    arrivals = api_get("/market-arrivals", {"limit": 500})
except requests.RequestException as exc:
    st.error(f"Could not load dashboard data: {exc}")
    st.stop()

filtered_summaries = [row for row in summaries if source_mode == "all" or (row["is_simulated"] == (source_mode == "simulated"))]
all_alerts = alerts
if source_mode == "observed":
    all_alerts = [row for row in all_alerts if not row.get("is_simulated", 0)]
elif source_mode == "simulated":
    all_alerts = [row for row in all_alerts if row.get("is_simulated", 0)]
open_alerts = [row for row in all_alerts if row["status"] == "open"]
if source_mode == "observed":
    actions = [row for row in actions if not row.get("is_simulated", 0)]
elif source_mode == "simulated":
    actions = [row for row in actions if row.get("is_simulated", 0)]
observed_count = sum(1 for row in filtered_summaries if not row["is_simulated"])
simulated_count = sum(1 for row in filtered_summaries if row["is_simulated"])

k1, k2, k3, k4 = st.columns(4)
k1.metric("Stored price observations", f"{health.get('observations', 0):,}")
k2.metric("Series in current view", len(filtered_summaries))
k3.metric("Open investigation alerts", len(open_alerts))
k4.metric("Observed / simulated series", f"{observed_count} / {simulated_count}")

st.subheader("1. Price movement explorer")
commodities = filters.get("commodities", [])
source_default = "Onion" if "Onion" in commodities else (commodities[0] if commodities else None)
selected_commodity = st.selectbox("Commodity", commodities, index=commodities.index(source_default) if source_default else 0) if commodities else None
if selected_commodity:
    params = {"source": source_mode, "commodity": selected_commodity}
    price_rows = api_get("/prices", params | {"limit": 12000})
    chart_data = pd.DataFrame(price_rows)
    if not chart_data.empty:
        chart_data["observed_date"] = pd.to_datetime(chart_data["observed_date"])
        chart_data = chart_data.sort_values("observed_date")
        type_filter = st.multiselect("Price series", sorted(chart_data["price_type"].unique()),
                                     default=[x for x in ["retail", "wholesale", "mandi_modal"] if x in set(chart_data["price_type"])])
        chart_data = chart_data[chart_data["price_type"].isin(type_filter)]
        chart_data["series"] = chart_data["price_type"] + " · " + chart_data["geography"] + " · " + chart_data["source"]
        fig = px.line(chart_data, x="observed_date", y="price_value", color="series",
                      markers=True, hover_data=["base_unit", "source_unit", "quality_status"],
                      labels={"observed_date": "Observation date", "price_value": "INR per normalized unit", "series": "Series"})
        fig.update_layout(height=430, legend_title_text="Price series", margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Only comparable products, units, locations and dates should be used for pass-through analysis. Gaps between average retail and wholesale prices are not net margins.")
        if st.button("Generate evidence-based AI explanation", key="explain_price"):
            try:
                explain_source = source_mode if source_mode != "all" else "observed"
                explanation = api_get("/analytics/explain", {"commodity": selected_commodity, "source": explain_source, "price_type": "retail"})
                st.session_state["price_explanation"] = explanation
            except requests.RequestException as exc:
                st.warning(f"Explanation unavailable: {exc}")
        if st.session_state.get("price_explanation"):
            explanation = st.session_state["price_explanation"]
            st.info(f"{explanation.get('mode', 'unknown')}: {explanation.get('explanation', '')}")
    else:
        st.warning("No observations in this view yet. Run an official source sync or switch to simulated demo data.")

st.subheader("2. Price transmission and recovery")
if selected_commodity:
    geo_options = sorted({row["geography"] for row in summaries if row["commodity"] == selected_commodity})
    default_geo = "SIMULATED - Telangana sample market" if "SIMULATED - Telangana sample market" in geo_options else (geo_options[0] if geo_options else None)
    selected_geo = st.selectbox("Geography / reporting market", geo_options, index=geo_options.index(default_geo) if default_geo else 0) if geo_options else None
    if selected_geo:
        source_for_model = "simulated" if selected_geo.startswith("SIMULATED") else "observed"
        try:
            model = api_get("/analytics/asymmetry", {"commodity": selected_commodity, "geography": selected_geo, "source": source_for_model})
        except requests.RequestException as exc:
            model = {"status": "error", "reason": str(exc)}
        if model.get("status") == "exploratory_result":
            m1, m2, m3 = st.columns(3)
            m1.metric("Upward response coefficient", f"{model['beta_up']:.3f}")
            m2.metric("Downward response coefficient", f"{model['beta_down']:.3f}")
            m3.metric("Asymmetry gap", f"{model['asymmetry_gap']:.3f}")
            st.write(model["interpretation"])
            st.caption(f"Exploratory short-run OLS · n={model['matched_observations']} · R²={model['r_squared']:.3f}. p-values: upward={model['beta_up_p_value']:.4f}, downward={model['beta_down_p_value']:.4f}. This is not a causal model.")
            with st.expander("Model limitations"):
                for item in model["limitations"]:
                    st.write(f"- {item}")
        else:
            st.warning(model.get("reason", "Not enough matched data for an analysis."))
            st.caption("The observed government series currently supplies a limited set of historical anchor points per report. The system needs at least 30 matched same-date observations before estimating this exploratory model.")

with st.expander("Advanced research: NARDL and price recovery"):
    st.caption("Research only. Observed and simulated datasets are kept separate. Results are associations, not causal explanations.")
    research_commodity = st.text_input("Commodity", value="Onion", key="research_commodity")
    research_geography = st.text_input("State or exact reporting geography", value="Telangana", key="research_geography")
    research_start = st.text_input("Start month (optional YYYY-MM)", key="research_start")
    research_end = st.text_input("End month (optional YYYY-MM)", key="research_end")
    if st.button("Run matched-panel research", key="run_research"):
        query = {"commodity": research_commodity.strip(), "geography": research_geography.strip(), "source": "observed"}
        if research_start.strip():
            query["start_month"] = research_start.strip()
        if research_end.strip():
            query["end_month"] = research_end.strip()
        for label, endpoint in [("NARDL model", "nardl"), ("Wholesale price recovery episodes", "recovery")]:
            st.markdown("**" + label + "**")
            try:
                result = api_get("/analytics/" + endpoint, query)
                panel = result.get("panel", {})
                if panel.get("unit_mapping_warning"):
                    st.warning(panel["unit_mapping_warning"])
                if result.get("status") in ("nardl_result", "ok"):
                    st.write(result.get("interpretation", ""))
                    if endpoint == "recovery" and result.get("events"):
                        st.dataframe(pd.DataFrame(result["events"]), hide_index=True)
                    st.json(result)
                else:
                    st.warning(result.get("reason", "No eligible matched observations."))
                    if panel:
                        st.json(panel)
            except requests.RequestException as exc:
                st.error(f"Research endpoint unavailable: {exc}")
    st.caption("Import historical observations using the backfill CLI. Provisional historical units require verification before publication.")

st.subheader("3. Household basket impact calculator")
st.write("Enter the quantity your household typically buys for one comparison period. The selected data source and geography determine whether the estimate can be calculated.")
if selected_commodity and selected_geo:
    available_retail = [row["commodity"] for row in summaries if row["geography"] == selected_geo and row["price_type"] == "retail" and (source_mode == "all" or row["is_simulated"] == (source_mode == "simulated"))]
    basket_candidates = list(dict.fromkeys(available_retail))
    basket_selected = st.multiselect("Products in your basket", basket_candidates, default=[x for x in ["Rice", "Onion", "Tomato", "Potato"] if x in basket_candidates][:3])
    quantities = {}
    if basket_selected:
        cols = st.columns(min(len(basket_selected), 4))
        for index, item in enumerate(basket_selected):
            with cols[index % len(cols)]:
                quantities[item] = st.number_input(f"{item} quantity (base unit)", min_value=0.0, value=5.0 if item == "Rice" else 2.0, step=0.5, key=f"qty_{item}_{selected_geo}")
    comparison_days = st.select_slider("Compare against", options=[7, 30, 90, 180, 365], value=30, format_func=lambda n: f"{n} days")
    if st.button("Calculate basket impact", disabled=not quantities):
        try:
            result = api_post("/analytics/basket", {"quantities": quantities, "geography": selected_geo,
                                                       "source": "simulated" if selected_geo.startswith("SIMULATED") else "observed",
                                                       "comparison_days": comparison_days})
            st.session_state["basket_result"] = result
        except requests.RequestException as exc:
            st.error(str(exc))
    result = st.session_state.get("basket_result")
    if result and result.get("status") == "ok":
        b1, b2, b3 = st.columns(3)
        b1.metric("Earlier basket cost", f"₹{result['comparison_basket_cost']:,.2f}")
        b2.metric("Latest basket cost", f"₹{result['current_basket_cost']:,.2f}")
        b3.metric("Cost difference", f"₹{result['additional_cost']:+,.2f}", f"{result['additional_cost_pct']:+.2f}%")
        st.dataframe(pd.DataFrame(result["line_items"]), use_container_width=True, hide_index=True)
        st.caption(result["caveat"])

st.subheader("4. Alerts and recommended investigations")
if open_alerts:
    st.dataframe(pd.DataFrame(open_alerts)[["created_at", "severity", "commodity", "geography", "code", "is_simulated", "message"]],
                 use_container_width=True, hide_index=True)
else:
    st.success("No open alerts for the selected data mode at the current thresholds.")

st.subheader("5. Action and outcome audit trail")
if actions:
    action_df = pd.DataFrame(actions)
    st.dataframe(action_df[["created_at", "action_type", "title", "status", "is_simulated", "expected_metric", "baseline_value", "observed_value", "outcome_notes"]],
                 use_container_width=True, hide_index=True)
    st.caption("Actions are recommendations for investigation or review. The app does not change market prices, place orders or execute financial transactions.")
    st.markdown("**Record the result of an intervention**")
    action_ids = [int(row["id"]) for row in actions]
    selected_action_id = st.selectbox("Action to update", action_ids, key="action_to_update")
    selected_action = next(row for row in actions if int(row["id"]) == selected_action_id)
    status_choice = st.selectbox("Action status", ["proposed", "approved", "completed", "rejected", "verified"],
                                 index=["proposed", "approved", "completed", "rejected", "verified"].index(selected_action["status"]))
    outcome_notes = st.text_area("Outcome notes", value=selected_action.get("outcome_notes", ""),
                                 placeholder="What changed after the action? Record evidence and dates.")
    observed_value = st.number_input("Observed metric after action (0 = not recorded)", min_value=0.0, value=0.0, step=0.1)
    if st.button("Save action outcome"):
        try:
            payload = {"status": status_choice, "outcome_notes": outcome_notes,
                       "observed_value": observed_value if observed_value > 0 else None}
            api_patch(f"/actions/{selected_action_id}", payload)
            st.success("Action outcome saved to the audit trail.")
            st.rerun()
        except requests.RequestException as exc:
            st.error(f"Could not save action outcome: {exc}")
else:
    st.caption("No recommendations created yet. Actions are generated from validated observed-data alerts.")

st.subheader("6. Data source health and provenance")
obs_col1, obs_col2, obs_col3, obs_col4 = st.columns(4)
obs_col1.metric("Observed records", f"{metrics['observed_observations']:,}")
obs_col2.metric("Simulated records", f"{metrics['simulated_observations']:,}")
obs_col3.metric("Source failures", metrics["source_run_failures"])
latency = metrics.get("mean_ingestion_duration_ms_last_50_successes")
obs_col4.metric("Mean ingest latency", f"{latency:.0f} ms" if latency is not None else "N/A")
if runs:
    run_df = pd.DataFrame(runs)
    st.dataframe(run_df[["started_at", "source", "status", "records_received", "records_saved", "error_message"]],
                 use_container_width=True, hide_index=True)
else:
    st.caption("No official source sync has run yet. Automatic source sync is enabled by default; you can also trigger it from the sidebar.")

with st.expander("Data definitions and guardrails"):
    st.markdown("""
    - **Observed public data:** fetched from the Department of Consumer Affairs or CEDA/AGMARKNET, with source and retrieved timestamp retained.
    - **Simulated demo data:** generated locally to demonstrate event handling and asymmetric price-recovery analysis. It is not evidence about actual markets.
    - **Price spread:** difference between matched published retail and wholesale averages. It is not retailer profit or margin.
    - **Asymmetric model:** exploratory short-run regression. A production research conclusion requires longer matched series, stationarity/cointegration testing, seasonality controls and robustness checks.
    - **Root causes:** AI explanations are hypotheses unless corroborated by matched supply, cost, demand and market evidence.
    """)

st.caption(f"PRICEPATH India · API observations: {health.get('observations', 0):,} · Dashboard refreshed {time.strftime('%H:%M:%S')}")


st.subheader("7. Data coverage, market arrivals and matchability")
price_coverage = coverage.get("price_series", [])
arrival_coverage = coverage.get("arrival_series", [])
if price_coverage:
    st.markdown("**Price observation coverage**")
    coverage_df = pd.DataFrame(price_coverage)
    visible_cols = [col for col in ["source", "market_level", "data_mode", "observations", "commodities",
                                    "geographies", "price_types", "first_observed_date", "latest_observed_date",
                                    "observation_age_days"] if col in coverage_df.columns]
    st.dataframe(coverage_df[visible_cols], use_container_width=True, hide_index=True)
else:
    st.info("No public price observations have been ingested yet. Use Sync official public sources.")
if arrival_coverage:
    st.markdown("**Market arrival coverage**")
    arrival_df = pd.DataFrame(arrival_coverage)
    visible_arrival_cols = [col for col in ["source", "market_level", "data_mode", "source_unit", "observations",
                                            "commodities", "geographies", "first_observed_date",
                                            "latest_observed_date", "observation_age_days"] if col in arrival_df.columns]
    st.dataframe(arrival_df[visible_arrival_cols], use_container_width=True, hide_index=True)
else:
    st.caption("No market-arrival observations have been ingested yet. Arrival quantity is kept separate from price data.")
if arrivals:
    arrivals_df = pd.DataFrame(arrivals)
    st.markdown("**Latest source-reported market arrivals**")
    st.dataframe(arrivals_df[["observed_date", "commodity", "geography", "quantity_value", "source_unit", "market_level"]].head(30),
                 use_container_width=True, hide_index=True)
    st.caption("Arrival units are displayed exactly as reported. Rows without a verified unit are not converted or used in quantity comparisons.")

matched_series = matchability.get("matched_series", [])
if matched_series:
    st.markdown("**Retail / wholesale date-match audit**")
    match_df = pd.DataFrame(matched_series)
    st.dataframe(match_df, use_container_width=True, hide_index=True)
else:
    st.warning("No exact same-source retail/wholesale date pairs are currently available for observed records.")
with st.expander("Data matching rules and limitations"):
    for note in coverage.get("notes", []) + matchability.get("limitations", []):
        st.write(f"- {note}")


st.subheader("Procurement quote workbench")
st.caption("Local, manually entered supplier quotes only. Enter all fees in INR, including explicit zeroes; no orders are executed or prices fetched.")
with st.form("procurement_quote_form"):
    c1, c2 = st.columns(2)
    commodity = c1.text_input("Required commodity", key="proc_commodity")
    spec = c2.text_input("Required grade / variety / cut", key="proc_spec")
    area = c1.text_input("Exact delivery area", key="proc_area")
    unit = c2.selectbox("Quote unit", ["kg", "litre", "piece", "dozen"], key="proc_unit")
    quantity = c1.number_input("Required quantity", min_value=0.01, value=10.0, step=1.0, key="proc_quantity")
    as_of = c2.date_input("Comparison date", value=date.today(), key="proc_asof")
    columns = ["supplier", "reference", "commodity", "specification", "geography", "unit", "currency",
               "quote_date", "valid_until", "unit_price", "minimum_quantity", "available_quantity",
               "delivery_fee", "additional_tax", "other_fee"]
    quote_df = st.data_editor(
        pd.DataFrame({key: pd.Series(dtype="object") for key in columns}),
        num_rows="dynamic", use_container_width=True, key="proc_quotes", hide_index=True,
        column_config={
            "quote_date": st.column_config.TextColumn("Quote date YYYY-MM-DD"),
            "valid_until": st.column_config.TextColumn("Valid until YYYY-MM-DD"),
            "currency": st.column_config.TextColumn("Currency (INR)"),
            "unit_price": st.column_config.TextColumn("Price per unit INR"),
            "additional_tax": st.column_config.TextColumn("Tax not included in price INR"),
            "delivery_fee": st.column_config.TextColumn("Delivery total INR"),
            "other_fee": st.column_config.TextColumn("Other fee total INR"),
        },
    )
    st.caption("Repeat the exact commodity, specification, geography and unit on each quote. Dates and all quantities/fees must be supplied. Quote entries are kept in the Streamlit server session and are not sent to the AI provider or saved in the public database. Use a private, local instance for confidential quotes.")
    submitted = st.form_submit_button("Compare delivered costs")
if submitted:
    from pricepath.services.procurement import compare_quotes
    try:
        quote_records = quote_df.astype(object).where(pd.notna(quote_df), None).to_dict(orient="records")
        st.session_state["proc_result"] = compare_quotes(
            {"commodity": commodity, "specification": spec, "geography": area, "unit": unit, "quantity": quantity},
            quote_records, as_of=as_of,
        )
    except ValueError as exc:
        st.session_state.pop("proc_result", None)
        st.error(str(exc))
proc_result = st.session_state.get("proc_result")
if proc_result:
    st.caption(f"Compared as of {proc_result['as_of']} for {proc_result['requirement']['commodity']}, "
               f"{proc_result['requirement']['specification']}, {proc_result['requirement']['geography']}, "
               f"{proc_result['requirement']['quantity']} {proc_result['requirement']['unit']}.")
    ranked = proc_result["ranked_quotes"]
    if ranked:
        st.metric("Lowest comparable delivered cost", "INR " + ranked[0]["delivered_total_inr"])
        st.dataframe(pd.DataFrame(ranked), hide_index=True, use_container_width=True)
        if proc_result["lowest_tied_count"] > 1:
            st.info("Multiple quotes share the lowest cost. No tie is broken automatically.")
        # Prefix spreadsheet formula characters in user-controlled text before CSV export.
        export_rows = pd.DataFrame(ranked).map(lambda x: "'" + x if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")) else x)
        st.download_button("Export ranked quote comparison", export_rows.to_csv(index=False),
                           file_name="procurement-comparison.csv", mime="text/csv")
    else:
        st.warning("No comparable quotes. Enter matching current, complete quotes.")
    if proc_result["excluded_quotes"]:
        st.write("Not comparable")
        st.dataframe(pd.DataFrame(proc_result["excluded_quotes"]), hide_index=True, use_container_width=True)
    st.caption(proc_result["note"])


with st.expander("Answer feedback (private operational summary)"):
    st.caption("Anonymous voluntary counts only. These may be unrepresentative; use source verification to investigate unsupported explanations.")
    if st.button("Load feedback counts", key="load_feedback_summary"):
        try:
            response = requests.get(f"{API_URL}/analytics/feedback-summary", timeout=15,
                                    headers={"x-pricepath-write-token": os.getenv("API_WRITE_TOKEN", "")})
            response.raise_for_status()
            counts = response.json()
            if counts["rows"]:
                st.dataframe(pd.DataFrame(counts["rows"]), hide_index=True, use_container_width=True)
            else:
                st.info("No feedback has been recorded.")
        except requests.RequestException:
            st.warning("Feedback summary is unavailable or this instance is not authorized.")
