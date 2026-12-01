"""INTAKE AGENT — looks at the photos you drop in inbox/<folder>/ and catalogs the item.

Put an optional notes.txt in the folder: flaws, what you paid ("cost: 12"), anything to mention.
"""
from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field

from .. import db
from ..browser.selectors import CONDITIONS
from ..config import INBOX_DIR
from ..llm import image_blocks, structured

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


class ItemFacts(BaseModel):
    brand: str = Field(description="Brand from tags/logos, or 'Unbranded'")
    category: str = Field(description="Vinted category path, e.g. 'Women > Clothing > Tops & t-shirts > T-shirts'")
    item_type: str
    size: str = Field(description="Size label as on the tag, or 'Unknown'")
    color: str
    material: str = Field(description="From care tag if visible, else best guess or 'Unknown'")
    condition: str = Field(description=f"One of: {', '.join(CONDITIONS)}")
    flaws: list[str]
    style_keywords: list[str] = Field(description="Searchable style words buyers use: y2k, vintage, coquette...")
    search_query: str = Field(description="Short query to find comparable listings, e.g. 'Lululemon Align leggings 6'")
    confidence_notes: str = Field(description="What you couldn't tell from the photos")


SYSTEM = """You catalog second-hand clothing for resale on Vinted (US).
Read tags, care labels, logos and fabric closely. Judge condition strictly from what's visible;
if you can't see a flaw, don't invent one, but if photos don't show tags, say so in confidence_notes.
Condition must be exactly one of: """ + ", ".join(CONDITIONS)


def photos_in(folder) -> list:
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXT)


def run() -> list[int]:
    """Catalog every new folder in inbox/. Returns new item ids."""
    db.init_db()
    with db.connect() as c:
        known = {r[0] for r in c.execute("SELECT folder FROM items")}
    created = []
    for folder in sorted(p for p in INBOX_DIR.iterdir() if p.is_dir() and p.name not in known):
        photos = photos_in(folder)
        if not photos:
            continue
        notes_file = folder / "notes.txt"
        notes = notes_file.read_text().strip() if notes_file.exists() else ""
        cost = re.search(r"cost:\s*\$?([\d.]+)", notes, re.I)

        content = image_blocks(photos) + [{"type": "text", "text": f"Owner's notes: {notes or '(none)'}"}]
        facts = structured(SYSTEM, content, ItemFacts)

        with db.connect() as c:
            cur = c.execute(
                """INSERT INTO items(folder, status, brand, category, size, color, material, condition,
                   notes, attributes, cost_basis, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (folder.name, "cataloged", facts.brand, facts.category, facts.size, facts.color,
                 facts.material, facts.condition, notes, facts.model_dump_json(),
                 float(cost.group(1)) if cost else 0, db.now()),
            )
            created.append(cur.lastrowid)
        db.log_action("intake", "catalog", json.dumps({"folder": folder.name, "brand": facts.brand}), cur.lastrowid)
        print(f"  cataloged #{cur.lastrowid}: {facts.brand} {facts.item_type} ({facts.size}, {facts.condition})")
    return created
