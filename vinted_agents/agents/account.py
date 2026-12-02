"""ACCOUNT MANAGER — tells you what to change in your closet.

  * price drops on listings that haven't sold (never below floor)
  * stale listings to retake photos for / delete and relist
Rule-based on purpose: these are simple, predictable decisions.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .. import db
from ..config import load_config


def _days_since(iso: str | None) -> float:
    if not iso:
        return 0
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 86400


def suggestions() -> list[dict]:
    cfg = load_config()
    out = []
    for item in db.items_with_status("listed"):
        age = _days_since(item["listed_at"])
        since_change = _days_since(item["last_price_change_at"])
        if age >= cfg.stale_after_days:
            out.append({"item": item, "kind": "stale", "text":
                        f"Listed {age:.0f} days. Retake the photos (natural light, worn or flat-lay), "
                        "or delete and relist it so it shows up as new."})
        elif since_change >= cfg.price_drop_after_days:
            new = round(item["list_price"] * (1 - cfg.price_drop_pct / 100))
            new = max(new, item["floor_price"] or 0)
            if new < item["list_price"]:
                out.append({"item": item, "kind": "price_drop", "new_price": new, "text":
                            f"No sale in {since_change:.0f} days. Drop ${item['list_price']:g} → ${new:g} "
                            "(Vinted notifies people who favourited it)."})
    return out


def apply_price_drop(item_id: int, new_price: float) -> None:
    db.update_item(item_id, list_price=new_price, last_price_change_at=db.now())
    db.log_action("account", "price_drop", f"${new_price}", item_id)
