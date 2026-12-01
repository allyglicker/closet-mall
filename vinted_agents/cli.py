"""Command line: python -m vinted_agents <command>"""
from __future__ import annotations

import argparse
import json
import random
import time

from . import approvals, db
from .config import load_config


def cmd_login(_):
    """Opens the agents' Chrome profile so you can sign up / log in to Vinted once."""
    from .browser.session import browser
    cfg = load_config()
    with browser() as (_, page):
        page.goto(cfg.base_url)
        input("Log in (or sign up) in the Chrome window, then press Enter here to save the session...")
    print("Saved. The agents will reuse this login.")


def cmd_doctor(args):
    """Checks that the page elements / API endpoints the agents rely on still exist."""
    from .browser import vinted
    from .browser.selectors import DOCTOR_PAGES
    from .browser.session import browser, find
    cfg = load_config()
    with browser() as (_, page):
        print("logged in:", vinted.is_logged_in(page))
        for path, keys in DOCTOR_PAGES:
            page.goto(cfg.base_url + path)
            time.sleep(3)
            for key in keys:
                try:
                    find(page, key, timeout_ms=3000)
                    print(f"  ✓ {path:12} {key}")
                except Exception:
                    print(f"  ✗ {path:12} {key}  <- update browser/selectors.py")
        if args.api:
            for name, fn in [("catalog search", lambda: vinted.search_comps(page, "levis jeans", 3)),
                             ("inbox", lambda: vinted.get_inbox(page, 3)),
                             ("sold orders", lambda: vinted.get_sold_orders(page))]:
                try:
                    print(f"  ✓ api {name}: {json.dumps(fn())[:200]}")
                except Exception as e:
                    print(f"  ✗ api {name}: {e}")


def cmd_intake(_):
    from .agents import intake
    intake.run()


def cmd_price(args):
    from .agents import pricing
    pricing.run(args.ids or None)


def cmd_list(args):
    from .agents import listing
    listing.run(args.ids or None)


def cmd_inbox(_):
    from .agents import messaging
    messaging.run()


def cmd_manage(_):
    from .agents import account
    account.run()


def cmd_sales(args):
    from .agents import sales
    if args.sync:
        sales.sync()
    print(json.dumps(sales.summary(), indent=2, default=str))


def cmd_ship(args):
    from .agents import sales
    sales.mark_shipped(args.sale_id)
    print(f"sale #{args.sale_id} marked shipped")


def cmd_queue(_):
    """Review drafted actions in the terminal: [a]pprove / [r]eject / [e]dit / [s]kip."""
    for row in approvals.pending():
        print(f"\n#{row['id']} [{row['agent']}/{row['action']}] {row['summary']}")
        choice = input("  a/r/e/s? ").strip().lower()
        if choice == "a":
            approvals.decide(row["id"], True)
        elif choice == "r":
            approvals.decide(row["id"], False)
        elif choice == "e":
            payload = json.loads(row["payload"])
            for k, v in payload.items():
                if k in ("text", "price"):
                    new = input(f"  {k} [{v}]: ").strip()
                    if new:
                        payload[k] = float(new) if k == "price" else new
            approvals.decide(row["id"], True, payload)
    if input("\nExecute approved actions on Vinted now? y/n ").strip().lower() == "y":
        approvals.execute_approved()


def cycle():
    from .agents import account, intake, listing, messaging, pricing, sales
    steps = [("sales sync", sales.sync), ("intake", intake.run), ("pricing", pricing.run),
             ("listing", listing.run), ("messaging", messaging.run), ("account", account.run),
             ("approved actions", approvals.execute_approved)]
    for name, fn in steps:
        print(f"→ {name}")
        try:
            fn()
        except Exception as e:  # one broken agent shouldn't stop the rest
            print(f"  ! {name} failed: {e}")


def cmd_run(args):
    while True:
        cycle()
        if not args.loop:
            break
        wait = random.randint(25 * 60, 45 * 60)  # irregular, human-ish cadence
        print(f"sleeping {wait // 60} min...")
        time.sleep(wait)


def cmd_dashboard(_):
    from .dashboard.app import app
    print("Dashboard on http://127.0.0.1:5055")
    app.run(port=5055, debug=False)


def main():
    db.init_db()
    ap = argparse.ArgumentParser(prog="vinted_agents")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login").set_defaults(fn=cmd_login)
    d = sub.add_parser("doctor"); d.add_argument("--api", action="store_true"); d.set_defaults(fn=cmd_doctor)
    sub.add_parser("intake").set_defaults(fn=cmd_intake)
    p = sub.add_parser("price"); p.add_argument("ids", nargs="*", type=int); p.set_defaults(fn=cmd_price)
    l = sub.add_parser("list"); l.add_argument("ids", nargs="*", type=int); l.set_defaults(fn=cmd_list)
    sub.add_parser("inbox").set_defaults(fn=cmd_inbox)
    sub.add_parser("manage").set_defaults(fn=cmd_manage)
    s = sub.add_parser("sales"); s.add_argument("--sync", action="store_true"); s.set_defaults(fn=cmd_sales)
    sh = sub.add_parser("ship"); sh.add_argument("sale_id", type=int); sh.set_defaults(fn=cmd_ship)
    sub.add_parser("queue").set_defaults(fn=cmd_queue)
    r = sub.add_parser("run"); r.add_argument("--loop", action="store_true"); r.set_defaults(fn=cmd_run)
    sub.add_parser("dashboard").set_defaults(fn=cmd_dashboard)
    args = ap.parse_args()
    args.fn(args)
