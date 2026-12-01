"""Approval queue executor. Every Vinted write goes through here, whether auto-posted or approved by you."""
from __future__ import annotations

import json

from . import db
from .browser import vinted
from .browser.session import RateLimited, browser

# actions that are just notes for you — approving them means "seen it"
INFO_ONLY = {"escalate", "rewrite_listing"}


def _perform(page, row: dict) -> str:
    p = json.loads(row["payload"])
    action = row["action"]
    if action == "post_listing":
        from .agents.listing import do_post
        return do_post(page, p["item_id"])
    if action == "send_reply":
        vinted.send_reply(page, p["conv_id"], p["text"])
    elif action == "accept_offer":
        vinted.accept_offer(page, p["conv_id"])
    elif action == "decline_offer":
        vinted.decline_offer(page, p["conv_id"])
    elif action == "counter_offer":
        vinted.counter_offer(page, p["conv_id"], p["price"])
    elif action == "change_price":
        item = db.get_item(p["item_id"])
        vinted.change_price(page, item["vinted_item_id"], p["price"])
        db.update_item(item["id"], list_price=p["price"], last_price_change_at=db.now())
    else:
        raise ValueError(f"unknown action {action}")
    return "ok"


def execute_with_page(page, qid: int) -> None:
    with db.connect() as c:
        row = dict(c.execute("SELECT * FROM queue WHERE id=?", (qid,)).fetchone())
    if row["action"] in INFO_ONLY:
        _set(qid, "done")
        return
    try:
        result = _perform(page, row)
    except RateLimited as e:
        _set(qid, "approved", f"waiting: {e}")  # stays approved, retried next run
        print(f"  ⏸  #{qid} postponed: {e}")
        return
    except Exception as e:
        _set(qid, "failed", str(e))
        print(f"  ✗ #{qid} failed: {e}")
        return
    _set(qid, "done")
    db.log_action(row["agent"], row["action"], f"{row['summary']} -> {result}", row["item_id"], on_vinted=True)
    print(f"  ✓ {row['summary']}")


def execute(qid: int) -> None:
    with browser() as (_, page):
        execute_with_page(page, qid)


def execute_approved() -> None:
    with db.connect() as c:
        ids = [r[0] for r in c.execute("SELECT id FROM queue WHERE status='approved' ORDER BY id")]
    if not ids:
        return
    with browser() as (_, page):
        for qid in ids:
            execute_with_page(page, qid)


def decide(qid: int, approve: bool, edited_payload: dict | None = None) -> None:
    with db.connect() as c:
        if edited_payload is not None:
            c.execute("UPDATE queue SET payload=? WHERE id=?", (json.dumps(edited_payload), qid))
        c.execute("UPDATE queue SET status=?, decided_at=? WHERE id=?",
                  ("approved" if approve else "rejected", db.now(), qid))


def _set(qid: int, status: str, error: str | None = None) -> None:
    with db.connect() as c:
        c.execute("UPDATE queue SET status=?, error=?, decided_at=COALESCE(decided_at, ?) WHERE id=?",
                  (status, error, db.now(), qid))


def pending() -> list[dict]:
    with db.connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM queue WHERE status='pending' ORDER BY id")]
