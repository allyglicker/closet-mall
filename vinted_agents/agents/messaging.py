"""MESSAGING AGENT — answers buyers and handles offers.

Hard rules enforced in code (not just in the prompt):
  * only replies when the buyer wrote last — never messages anyone first
  * never accepts or counters below the item's floor price
  * never sends contact info / off-platform payment talk (Vinted bans accounts for this)
"""
from __future__ import annotations

import json
import re

from anthropic import beta_tool

from .. import db
from ..browser import vinted
from ..browser.session import browser
from ..config import load_config

from ..llm import run_agent

SYSTEM = """You are the seller on Vinted (US), replying to buyers about your second-hand clothes.
Voice: friendly, short (1-3 sentences), casual but not fake. Sign nothing. No emojis spam (one is fine).
Facts: only state what's in the item details. If you don't know (exact measurement not given, etc.), call escalate_to_owner.
Offers: accept if >= list price minus the allowed discount; between floor and that -> counter somewhere in the middle;
below floor -> politely counter at or slightly above floor (or decline if absurdly low, e.g. < 50% of list).
Bundles, returns, damage claims, anything about shipping problems, or anything weird -> escalate_to_owner.
NEVER share email/phone/social handles or suggest paying outside Vinted.
Do exactly one action per conversation unless a reply + offer response are both needed."""

FORBIDDEN = re.compile(r"(@|venmo|paypal|zelle|cash ?app|whats ?app|instagram|\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b|outside (of )?vinted)", re.I)


def run() -> None:
    db.init_db()
    with browser() as (_, page):
        for conv in vinted.get_inbox(page):
            if conv["unread"]:
                handle(page, conv["id"])


def handle(page, conv_id: str) -> None:
    cfg = load_config()
    conv = vinted.get_conversation(page, conv_id)
    msgs = conv["messages"]
    if not msgs or msgs[-1]["from_buyer"] is False:
        return  # we spoke last; never double-message
    with db.connect() as c:
        row = c.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
        if row and row["last_seen_message_id"] == msgs[-1]["id"]:
            return
        item = c.execute("SELECT * FROM items WHERE vinted_item_id=?", (conv["vinted_item_id"],)).fetchone()
    item = dict(item) if item else None

    auto = cfg.auto("messaging")
    floor = (item or {}).get("floor_price")
    list_price = (item or {}).get("list_price")

    def act(action: str, payload: dict, summary: str) -> str:
        payload["conv_id"] = conv_id
        qid = db.enqueue("messaging", action, payload, summary, item and item["id"])
        if auto and action != "escalate":
            from ..approvals import execute_with_page
            execute_with_page(page, qid)
            return "done"
        return "queued for owner approval"

    @beta_tool
    def reply(text: str) -> str:
        """Send a chat message to the buyer.

        Args:
            text: The message, 1-3 sentences.
        """
        if FORBIDDEN.search(text):
            return "Blocked: message looks like it contains contact/off-platform info. Rewrite."
        return act("send_reply", {"text": text}, f"Reply to {conv['buyer']}: {text}")

    @beta_tool
    def accept_offer() -> str:
        """Accept the buyer's current offer."""
        if not item:
            return "Blocked: item isn't in our database, so there's no floor price. Escalate instead."
        if floor and conv["offer_price"] and conv["offer_price"] < floor:
            return f"Blocked: offer ${conv['offer_price']} is below floor ${floor}. Counter instead."
        return act("accept_offer", {}, f"Accept {conv['buyer']}'s offer of ${conv['offer_price']}")

    @beta_tool
    def counter_offer(price: float) -> str:
        """Counter the buyer's offer with a new price.

        Args:
            price: Counter price in USD.
        """
        if not item:
            return "Blocked: item isn't in our database, so there's no floor price. Escalate instead."
        if floor and price < floor:
            return f"Blocked: ${price} is below floor ${floor}."
        return act("counter_offer", {"price": price}, f"Counter {conv['buyer']} at ${price}")

    @beta_tool
    def decline_offer() -> str:
        """Decline the buyer's current offer (pair with a polite reply)."""
        return act("decline_offer", {}, f"Decline {conv['buyer']}'s offer of ${conv['offer_price']}")

    @beta_tool
    def escalate_to_owner(reason: str) -> str:
        """Hand this conversation to the human owner. Use when unsure.

        Args:
            reason: What the owner needs to answer or decide.
        """
        with db.connect() as c:
            c.execute("UPDATE conversations SET escalated=1 WHERE id=?", (conv_id,))
        return act("escalate", {"reason": reason}, f"NEEDS YOU — {conv['buyer']}: {reason}")

    details = {k: item[k] for k in ("title", "description", "brand", "size", "condition", "color", "material")} if item else None
    discount = cfg.max_discount_pct_without_asking
    prompt = (
        f"Item details: {json.dumps(details) if details else 'UNKNOWN (not in our database) — escalate unless trivial'}\n"
        f"List price: ${list_price}  Floor: ${floor}  Auto-accept at or above: "
        f"${round(list_price * (1 - discount / 100), 2) if list_price else 'n/a'}\n"
        f"Buyer: {conv['buyer']} (feedback {conv['buyer_feedback']})  Current offer: {conv['offer_price']}\n"
        f"Transaction status: {conv['transaction_status']}\n\nConversation (oldest first):\n"
        + "\n".join(f"{'BUYER' if m['from_buyer'] else 'ME' if m['from_buyer'] is False else 'SYSTEM'}: {m['text']}"
                    for m in msgs[-20:])
    )
    run_agent(SYSTEM, prompt, tools=[reply, accept_offer, counter_offer, decline_offer, escalate_to_owner],
              effort="medium", max_iterations=6)

    with db.connect() as c:
        c.execute("""INSERT INTO conversations(id, item_id, buyer, last_seen_message_id, updated_at)
                     VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET last_seen_message_id=excluded.last_seen_message_id,
                     updated_at=excluded.updated_at""",
                  (conv_id, item and item["id"], conv["buyer"], msgs[-1]["id"], db.now()))
    print(f"  handled conversation with {conv['buyer']}")
