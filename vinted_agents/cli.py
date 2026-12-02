"""Command line: python -m vinted_agents <command>"""
from __future__ import annotations

import argparse
import json

from . import db


def process_new() -> None:
    """Intake -> pricing -> listing for everything new in inbox/."""
    from .agents import intake, listing, pricing
    for name, fn in [("intake", intake.run), ("pricing", pricing.run), ("listing", listing.run)]:
        print(f"→ {name}")
        try:
            fn()
        except Exception as e:  # one failure shouldn't stop the rest
            print(f"  ! {name} failed: {e}")


def main():
    db.init_db()
    ap = argparse.ArgumentParser(prog="vinted_agents")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="catalog, price and write listings for new items in inbox/")
    sub.add_parser("dashboard", help="open the dashboard at http://127.0.0.1:5055")
    p = sub.add_parser("price", help="re-price items by id"); p.add_argument("ids", nargs="+", type=int)
    sub.add_parser("sales", help="print sales summary")
    args = ap.parse_args()

    if args.cmd == "run":
        process_new()
    elif args.cmd == "dashboard":
        from .dashboard.app import PORT, app
        print(f"Closet Mall is open: http://127.0.0.1:{PORT}")
        app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
    elif args.cmd == "price":
        from .agents import pricing
        pricing.run(args.ids)
    elif args.cmd == "sales":
        from .agents import sales
        print(json.dumps(sales.summary(), indent=2, default=str))
