"""LISTING AGENT — writes the title/description and posts the listing (or queues it for approval)."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field

from .. import db
from ..config import INBOX_DIR, load_config
from ..llm import structured
from .intake import photos_in


class ListingCopy(BaseModel):
    title: str = Field(description="Max 60 chars. Brand + item + key detail + size. No emojis, no ALL CAPS.")
    description: str = Field(description="3-6 short lines: what it is, fit/measurements if known, material, "
                                         "condition incl. every flaw, then 3-5 hashtags on the last line.")


SYSTEM = """You write Vinted (US) listings that sell. Buyers search by brand, item type, size and style words.
Be accurate and honest: always disclose flaws listed in the facts — undisclosed flaws cause returns and bad reviews.
No fake urgency, no keyword stuffing of unrelated brands (Vinted removes those listings)."""


def run(item_ids: list[int] | None = None) -> None:
    cfg = load_config()
    items = [db.get_item(i) for i in item_ids] if item_ids else db.items_with_status("priced")
    for item in items:
        attrs = json.loads(item["attributes"] or "{}")
        copy = structured(SYSTEM, f"Facts: {json.dumps(attrs)}\nOwner notes: {item['notes'] or '(none)'}", ListingCopy)
        db.update_item(item["id"], title=copy.title[:60], description=copy.description, status="drafted")
        item = db.get_item(item["id"])
        payload = {"item_id": item["id"]}
        summary = f"Post '{item['title']}' at ${item['list_price']} (floor ${item['floor_price']})"
        if cfg.auto("listing"):
            from ..approvals import execute
            qid = db.enqueue("listing", "post_listing", payload, summary, item["id"])
            execute(qid)
        else:
            db.enqueue("listing", "post_listing", payload, summary, item["id"])
            print(f"  #{item['id']}: drafted -> approval queue: {summary}")


def do_post(page, item_id: int) -> str:
    """Called by the approval executor."""
    from ..browser import vinted
    item = db.get_item(item_id)
    photos = photos_in(INBOX_DIR / item["folder"])
    res = vinted.post_listing(page, item, photos)
    db.update_item(item_id, status="listed", listed_at=db.now(), last_price_change_at=db.now(), **res)
    return res["vinted_url"]
