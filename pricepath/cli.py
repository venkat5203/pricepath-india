from __future__ import annotations

import argparse
import logging
import random
import time

from pricepath.config import settings
from pricepath.db import init_db
from pricepath.pipeline import generate_price_alerts, run_sync
from pricepath.simulator import COMMODITIES, emit_demo_event, seed_demo_data


def main() -> None:
    parser = argparse.ArgumentParser(prog="pricepath", description="PRICEPATH India operations CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Initialize the local SQLite database")
    seed = sub.add_parser("seed-demo", help="Insert explicitly labelled synthetic historical data")
    seed.add_argument("--days", type=int, default=730)
    sub.add_parser("sync", help="Fetch public DoCA and CEDA price data")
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
