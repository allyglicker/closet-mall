"""LISTING AGENT — writes the title/description and builds a ready-to-post card for the dashboard."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field

from .. import db
from ..llm import structured


class ListingCopy(BaseModel):
    title: str = Field(description="Max 60 chars. Brand + item + key detail + size. No emojis, no ALL CAPS.")
    description: str = Field(description="3-6 short lines: what it is, fit/measurements if known, material, "
                                         "condition incl. every flaw, then 3-5 hashtags on the last line.")


SYSTEM = """You write Vinted (US) listings that sell. Buyers search by brand, item type, size and style words.
Be accurate and honest: always disclose flaws listed in the facts, since undisclosed flaws cause returns and bad reviews.
No fake urgency, and no keyword stuffing with unrelated brands (Vinted removes those listings)."""


def run(item_ids: list[int] | None = None) -> None:
    items = [db.get_item(i) for i in item_ids] if item_ids else db.items_with_status("priced")
    for item in items:
        attrs = json.loads(item["attributes"] or "{}")
        copy = structured(SYSTEM, f"Facts: {json.dumps(attrs)}\nOwner notes: {item['notes'] or '(none)'}", ListingCopy)
        db.update_item(item["id"], title=copy.title[:60], description=copy.description, status="ready")
        db.log_action("listing", "draft", copy.title, item["id"])
        print(f"  #{item['id']}: ready to post: {copy.title} (${item['list_price']})")


def mark_posted(item_id: int, vinted_url: str = "") -> None:
    db.update_item(item_id, status="listed", listed_at=db.now(), last_price_change_at=db.now(),
                   vinted_url=vinted_url or None)
    db.log_action("listing", "posted", vinted_url, item_id)
