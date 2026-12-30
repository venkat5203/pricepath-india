from __future__ import annotations

import argparse
import logging
import json
from pathlib import Path
import random
import time

from pricepath.config import settings
from pricepath.db import init_db
from pricepath.export import export_powerbi_csv
from pricepath.pipeline import backfill_idp_history, generate_price_alerts, run_sync
from pricepath.simulator import COMMODITIES, emit_demo_event, seed_demo_data


def main() -> None:
    parser = argparse.ArgumentParser(prog="pricepath", description="PRICEPATH India operations CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Initialize the local SQLite database")
    seed = sub.add_parser("seed-demo", help="Insert explicitly labelled synthetic historical data")
    seed.add_argument("--days", type=int, default=730)
    sub.add_parser("sync", help="Fetch public DoCA and CEDA price data")
    backfill = sub.add_parser("backfill-idp", help="Import historical DoCA daily state-level data from India Data Portal")
    backfill.add_argument("--state", default="Telangana", help="State name; use 'all' to import all states")
    backfill.add_argument("--start-date", default=None, help="Optional inclusive YYYY-MM-DD start date")
    backfill.add_argument("--end-date", default=None, help="Optional inclusive YYYY-MM-DD end date")
    backfill.add_argument("--commodity", default=None, help="Exact source commodity label, e.g. Onion")
    backfill.add_argument("--batch-size", type=int, default=5000)
    export = sub.add_parser("export-powerbi", help="Export observed analytical tables to CSV for Power BI")
    export.add_argument("--output", default="./exports")
    export.add_argument("--include-simulated", action="store_true", help="Include explicitly labelled synthetic rows")
    research = sub.add_parser("research-case", help="Run reproducible historical NARDL and recovery study")
    research.add_argument("--commodity", required=True)
    research.add_argument("--geography", required=True)
    research.add_argument("--start-month")
    research.add_argument("--end-month")
    research.add_argument("--output", default="./exports/research_case.json")
    robust = sub.add_parser("research-robustness", help="Run predeclared sensitivity, fixed break and walk-forward checks")
    robust.add_argument("--commodity", required=True)
    robust.add_argument("--geography", required=True)
    robust.add_argument("--start-month", required=True)
    robust.add_argument("--end-month", required=True)
    robust.add_argument("--break-month")
    robust.add_argument("--output", default="./exports/research_robustness.json")
    compare = sub.add_parser("research-compare", help="Compare a predeclared commodity family in a common window")
    compare.add_argument("--commodities", nargs="+", required=True)
    compare.add_argument("--geography", required=True)
    compare.add_argument("--start-month", required=True)
    compare.add_argument("--end-month", required=True)
    compare.add_argument("--output", default="./exports/research_comparison.json")
    energy = sub.add_parser("energy-context", help="Export monthly World Bank global crude oil context")
    energy.add_argument("--start-year", type=int, required=True)
    energy.add_argument("--end-year", type=int, required=True)
    energy.add_argument("--output", default="./exports/energy_context.json")
    weather = sub.add_parser("weather-context", help="Export monthly public NASA POWER context")
    weather.add_argument("--location", default="Hyderabad", choices=["Hyderabad"])
    weather.add_argument("--start-year", type=int, required=True)
    weather.add_argument("--end-year", type=int, required=True)
    weather.add_argument("--output", default="./exports/weather_context.json")
    simulate = sub.add_parser("simulate", help="Continuously emit labelled synthetic price events")
    simulate.add_argument("--interval", type=int, default=settings.simulator_interval_seconds)
    simulate.add_argument("--once", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_db()

    if args.command == "init":
        print(f"Database initialized at {settings.database_path}")
    elif args.command == "seed-demo":
        received, saved = seed_demo_data(args.days)
        print(f"Inserted {saved:,} synthetic observations (received={received:,}).")
    elif args.command == "sync":
        print(run_sync())
    elif args.command == "backfill-idp":
        state_filter = None if args.state.casefold() == "all" else args.state
        result = backfill_idp_history(state_filter=state_filter, start_date=args.start_date,
                                      end_date=args.end_date, batch_size=max(100, min(args.batch_size, 50000)), commodity_filter=args.commodity)
        print(result)
        if any(source["status"] != "success" for source in result["sources"]):
            raise SystemExit(1)
    elif args.command == "export-powerbi":
        print(export_powerbi_csv(args.output, include_simulated=args.include_simulated))
    elif args.command == "research-case":
        from pricepath.services.econometrics import estimate_nardl, analyze_price_recovery
        options = {"start_month": args.start_month, "end_month": args.end_month}
        result = {"nardl": estimate_nardl(args.commodity, args.geography, **options),
                  "recovery": analyze_price_recovery(args.commodity, args.geography, **options)}
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        print(f"Research results: {target}; model={result['nardl']['status']}; recovery={result['recovery']['status']}")
        if result["nardl"]["status"] != "nardl_result":
            raise SystemExit(1)
    elif args.command == "research-robustness":
        from pricepath.services.robustness import research_robustness
        result = research_robustness(args.commodity, args.geography, args.start_month, args.end_month, args.break_month)
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        print(f"Robustness results: {target}; status={result['status']}")
        if result["status"] != "ok":
            raise SystemExit(1)
    elif args.command == "research-compare":
        from pricepath.services.comparison import commodity_comparison
        result = commodity_comparison(args.commodities, args.geography, args.start_month, args.end_month)
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        print(f"Commodity comparison: {target}; {len(result['results'])} specifications")
    elif args.command == "energy-context":
        import csv
        from pricepath.sources.energy import fetch_energy_context
        result = fetch_energy_context(args.start_year, args.end_year)
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        with target.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(result["rows"][0]))
            writer.writeheader()
            writer.writerows(result["rows"])
        print(f"Energy context: {sum(row['status']=='observed' for row in result['rows'])} observed / {len(result['rows'])} months; {target}")
    elif args.command == "weather-context":
        import csv
        from pricepath.sources.weather import fetch_weather
        result = fetch_weather(args.location, args.start_year, args.end_year)
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        csv_path = target.with_suffix(".csv")
        rows = result["rows"]
        with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Weather context: {sum(row['status']=='complete' for row in rows)} complete / {len(rows)} months; {target}; {csv_path}")
    elif args.command == "simulate":
        commodities = list(COMMODITIES)
        print(f"Starting labelled synthetic event stream every {args.interval}s. Press Ctrl+C to stop.")
        while True:
            commodity = random.choice(commodities)
            shock = random.choice([round(random.uniform(0.005, 0.035), 4), round(random.uniform(0.12, 0.25), 4)])
            event = emit_demo_event(commodity, shock)
            event["new_alerts"] = generate_price_alerts(source_mode="simulated")
            print(event, flush=True)
            if args.once:
                break
            time.sleep(max(args.interval, 2))


if __name__ == "__main__":
    main()
