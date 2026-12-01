"""ACCOUNT MANAGER — keeps the closet healthy.

  * syncs views/favourites for every live listing
  * drops the price on stale listings (never below floor)
  * flags listings that are getting no views (bad photos/title) for a rewrite
  * reminders: orders waiting to ship, cash out your balance
Rule-based on purpose: these are simple, predictable decisions.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .. import db
from ..browser import vinted
from ..browser.session import browser
from ..config import load_config


def _days_since(iso: str | None) -> float:
    if not iso:
        return 0
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 86400


def run() -> None:
    cfg = load_config()
    listed = db.items_with_status("listed")
    with browser() as (_, page):
        stats = {}
        try:
            stats = {i["vinted_item_id"]: i for i in vinted.get_my_items(page, vinted.current_user_id(page))}
        except Exception as e:
            print(f"  couldn't sync listing stats: {e}")

        for item in listed:
            s = stats.get(item["vinted_item_id"] or "", {})
            age = _days_since(item["listed_at"])
            since_change = _days_since(item["last_price_change_at"])
            if age >= 7 and (s.get("views") or 0) < 15:
                db.enqueue("account", "rewrite_listing", {"item_id": item["id"]},
                           f"#{item['id']} '{item['title']}' has {s.get('views', '?')} views after {age:.0f} days — "
                           "retake photos / rewrite title", item["id"])
            if since_change >= cfg.price_drop_after_days:
                new = round(item["list_price"] * (1 - cfg.price_drop_pct / 100), 0)
                if cfg.never_below_floor and item["floor_price"]:
                    new = max(new, item["floor_price"])
                if new < item["list_price"]:
                    summary = f"Drop #{item['id']} '{item['title']}' ${item['list_price']} -> ${new} ({age:.0f} days listed)"
                    qid = db.enqueue("account", "change_price", {"item_id": item["id"], "price": new}, summary, item["id"])
                    if cfg.auto("account"):
                        from ..approvals import execute_with_page
                        execute_with_page(page, qid)
                    else:
                        print(f"  queued: {summary}")

    with db.connect() as c:
        to_ship = c.execute("SELECT COUNT(*) FROM sales WHERE shipping_status='to_ship'").fetchone()[0]
    if to_ship:
        print(f"  📦 {to_ship} order(s) waiting for you to ship — `python -m vinted_agents sales` to see them")
    db.log_action("account", "health_check", json.dumps({"listed": len(listed), "to_ship": to_ship}))
