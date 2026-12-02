"""MESSAGING AGENT — you paste a buyer's message, it drafts the reply + what to do with any offer.

Rules enforced in code, not just in the prompt:
  * never recommends accepting or countering below the item's floor price
  * strips drafts that mention contact info / paying outside Vinted (Vinted bans accounts for this)
"""
from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, Field

from .. import db
from ..config import load_config
from ..llm import structured

SYSTEM = """You help a Vinted (US) seller reply to buyers about their second-hand clothes.
Voice: friendly, short (1-3 sentences), casual but not fake. No signature. One emoji max.
Only state facts that are in the item details. If the buyer asks something the details don't answer
(exact measurements, smell, fit on a body...), set needs_you to the question the seller has to answer, and
write the draft with a [BLANK] where that answer goes.
Offers: accept if >= the auto-accept price; between floor and auto-accept, counter roughly in the middle;
below floor, counter at or slightly above the floor; decline only if absurd (< 50% of list).
Bundles, returns, damage claims, shipping problems, or anything weird -> set needs_you and keep the draft neutral.
NEVER include email/phone/social handles or suggest paying outside Vinted."""

FORBIDDEN = re.compile(r"(venmo|paypal|zelle|cash ?app|whats ?app|instagram|\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b|"
                       r"outside (of )?vinted|[\w.]+@[\w.]+)", re.I)


class Draft(BaseModel):
    reply: str = Field(description="Message to paste into Vinted")
    offer_decision: Literal["none", "accept", "counter", "decline"]
    counter_price: float | None = Field(description="Only when offer_decision is counter")
    needs_you: str = Field(description="What the seller must check/decide before sending, or empty string")


def draft_reply(item_id: int, buyer_message: str, offer: float | None = None, buyer: str = "") -> dict:
    cfg = load_config()
    item = db.get_item(item_id)
    auto_accept = round(item["list_price"] * (1 - cfg.max_discount_pct_without_asking / 100), 2)
    details = {k: item[k] for k in ("title", "description", "brand", "size", "condition", "color", "material", "notes")}
    prompt = (f"Item details: {json.dumps(details)}\n"
              f"List price: ${item['list_price']}  Floor: ${item['floor_price']}  Auto-accept at or above: ${auto_accept}\n"
              f"Buyer's offer: {f'${offer}' if offer else 'none'}\n\n"
              f"Buyer's message(s) (pasted by the seller, may include earlier back-and-forth):\n{buyer_message}")
    d = structured(SYSTEM, prompt, Draft)

    # hard guardrails
    floor = item["floor_price"] or 0
    if d.offer_decision == "accept" and offer and offer < floor:
        d.offer_decision, d.counter_price = "counter", floor
        d.needs_you = (d.needs_you + " " if d.needs_you else "") + f"Offer was below your ${floor:g} floor, so changed to a counter."
    if d.offer_decision == "counter" and (d.counter_price or 0) < floor:
        d.counter_price = floor
    if FORBIDDEN.search(d.reply):
        d.needs_you = "The draft mentioned contact or payment info outside Vinted. Rewrite it before sending."
        d.reply = FORBIDDEN.sub("[removed]", d.reply)

    out = d.model_dump()
    with db.connect() as c:
        c.execute("""INSERT INTO chats(item_id, buyer, buyer_message, offer, draft, decision, counter_price, needs_you, at)
                     VALUES (?,?,?,?,?,?,?,?,?)""",
                  (item_id, buyer, buyer_message, offer, d.reply, d.offer_decision, d.counter_price, d.needs_you, db.now()))
    db.log_action("messaging", "draft_reply", d.offer_decision, item_id)
    return out
