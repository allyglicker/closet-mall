"""Closet Mall: each agent runs a shop. Ready-to-post cards, reply helper, shipping, sales, and a Claude Code terminal."""
from __future__ import annotations

import re
import shutil
import threading
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, send_from_directory, url_for

from .. import db
from ..agents import account, listing, messaging, sales
from ..agents.intake import IMAGE_EXT, RAW_EXT, normalize_folder, photos_in
from ..config import INBOX_DIR
from . import terminal

PORT = 5055
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024  # plenty for ~20 iPhone photos
app.config["TEMPLATES_AUTO_RELOAD"] = True  # edits to mall.html (e.g. from the Info Desk) show on refresh
terminal.register(app, PORT)
_job = {"running": False, "last": ""}


def _has_photos(folder: Path) -> bool:
    return any(p.suffix.lower() in IMAGE_EXT | RAW_EXT for p in folder.iterdir())


def _new_folders() -> list[str]:
    with db.connect() as c:
        known = {r[0] for r in c.execute("SELECT folder FROM items")}
    return sorted(p.name for p in INBOX_DIR.iterdir() if p.is_dir() and p.name not in known and _has_photos(p))


def _start_job() -> None:
    def work():
        from ..cli import process_new
        _job.update(running=True, last="")
        try:
            process_new()
            _job["last"] = "All done! New listings are at Blossom's."
        except Exception as e:
            _job["last"] = f"Something went wrong: {e}"
        finally:
            _job["running"] = False
    if not _job["running"]:
        _job["running"] = True  # set before the thread starts so the page shows "busy" right away
        threading.Thread(target=work, daemon=True).start()


def back(**args):
    """Send the browser back to the shop the form came from."""
    return redirect(url_for("index", **args) + "#" + request.form.get("back", ""))


@app.route("/")
def index():
    db.init_db()
    ready = db.items_with_status("ready")
    for it in ready:
        it["photos"] = [p.name for p in photos_in(INBOX_DIR / it["folder"])]
    with db.connect() as c:
        chat = None
        if request.args.get("chat"):
            row = c.execute("SELECT * FROM chats WHERE id=?", (request.args["chat"],)).fetchone()
            chat = dict(row) if row else None
        stuck = [dict(r) for r in c.execute("SELECT * FROM items WHERE status IN ('cataloged','priced') ORDER BY id")]
        priced = [dict(r) for r in c.execute(
            "SELECT * FROM items WHERE list_price IS NOT NULL ORDER BY id DESC LIMIT 30")]
        chats_today = c.execute("SELECT COUNT(*) FROM chats WHERE at >= date('now')").fetchone()[0]
    s = sales.summary()
    return render_template(
        "mall.html", ready=ready, listed=db.items_with_status("listed"),
        replyable=db.items_with_status("listed", "ready"), stuck=stuck, priced=priced,
        tips=account.suggestions(), s=s, chat=chat, chats_today=chats_today,
        new_folders=_new_folders(), job=_job, token=terminal.TOKEN,
        level=1 + s["sold"] // 5, level_pct=int((s["sold"] % 5) / 5 * 100))


@app.route("/photo/<int:item_id>/<name>")
def photo(item_id: int, name: str):
    item = db.get_item(item_id) or abort(404)
    folder = INBOX_DIR / item["folder"]
    if name not in {p.name for p in photos_in(folder)}:
        abort(404)
    return send_from_directory(folder, name)


@app.post("/process")
def process():
    _start_job()
    return back()


@app.post("/upload")
def upload():
    """Hand photos to Tilly: saves them as a new inbox/<item-name>/ folder (+ notes.txt)."""
    name = request.form.get("name", "").strip() or datetime.now().strftime("item-%m%d-%H%M")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "item"
    folder, n = INBOX_DIR / slug, 2
    while folder.exists():
        folder, n = INBOX_DIR / f"{slug}-{n}", n + 1
    folder.mkdir(parents=True)
    saved = 0
    for i, f in enumerate(request.files.getlist("photos")):
        ext = Path(f.filename or "").suffix.lower()
        if ext in IMAGE_EXT | RAW_EXT:
            f.save(folder / f"{i + 1:02d}{ext}")
            saved += 1
    if not saved:
        shutil.rmtree(folder)
        return back(err="No photos came through. Use JPG, PNG, WEBP or iPhone HEIC files.")
    notes = request.form.get("notes", "").strip()
    cost = request.form.get("cost", "").strip()
    if notes or cost:
        (folder / "notes.txt").write_text((f"cost: {cost}\n" if cost else "") + notes)
    try:
        normalize_folder(folder)
    except Exception as e:
        return back(err=f"Saved the photos, but couldn't convert some of them: {e}")
    if request.form.get("go"):
        _start_job()
    return back()


@app.post("/item/<int:item_id>/price")
def set_price(item_id: int):
    db.update_item(item_id, list_price=float(request.form["list_price"]), floor_price=float(request.form["floor_price"]))
    return back()


@app.post("/item/<int:item_id>/posted")
def posted(item_id: int):
    listing.mark_posted(item_id, request.form.get("vinted_url", "").strip())
    return back()


@app.post("/item/<int:item_id>/sold")
def sold(item_id: int):
    sales.mark_sold(item_id, float(request.form["price"]), request.form.get("buyer", "").strip())
    return back()


@app.post("/item/<int:item_id>/drop")
def drop(item_id: int):
    account.apply_price_drop(item_id, float(request.form["price"]))
    return back()


@app.post("/ship/<int:sale_id>")
def ship(sale_id: int):
    sales.mark_shipped(sale_id)
    return back()


@app.post("/reply")
def reply():
    offer = request.form.get("offer", "").strip()
    try:
        messaging.draft_reply(int(request.form["item_id"]), request.form["message"],
                              float(offer) if offer else None, request.form.get("buyer", "").strip())
    except Exception as e:
        return back(err=f"Coco couldn't draft a reply: {e}")
    with db.connect() as c:
        chat_id = c.execute("SELECT MAX(id) FROM chats").fetchone()[0]
    return back(chat=chat_id)
