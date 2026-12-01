"""Local dashboard: approval queue, things that need you, orders to ship, sales + profit."""
from __future__ import annotations

import json
import threading

from flask import Flask, redirect, render_template, request, url_for

from .. import approvals, db
from ..agents import sales
from ..config import load_config

app = Flask(__name__)
_running = threading.Lock()


@app.route("/")
def index():
    db.init_db()
    with db.connect() as c:
        queue = [dict(r) | {"payload_obj": json.loads(r["payload"])} for r in
                 c.execute("SELECT * FROM queue WHERE status IN ('pending','approved','failed') ORDER BY id DESC")]
        items = [dict(r) for r in c.execute("SELECT * FROM items ORDER BY id DESC LIMIT 200")]
        log = [dict(r) for r in c.execute("SELECT * FROM action_log ORDER BY id DESC LIMIT 30")]
    cfg = load_config()
    switches = {a: cfg.auto(a) for a in ("listing", "messaging", "account")}
    return render_template("index.html", queue=queue, items=items, log=log, s=sales.summary(),
                           switches=switches, kill=cfg.kill_switch, busy=_running.locked())


@app.post("/queue/<int:qid>")
def decide(qid: int):
    approve = request.form["decision"] == "approve"
    with db.connect() as c:
        payload = json.loads(c.execute("SELECT payload FROM queue WHERE id=?", (qid,)).fetchone()[0])
    if "text" in request.form:
        payload["text"] = request.form["text"]
    if request.form.get("price"):
        payload["price"] = float(request.form["price"])
    approvals.decide(qid, approve, payload)
    return redirect(url_for("index"))


@app.post("/execute")
def execute():
    def work():
        with _running:
            approvals.execute_approved()
    if not _running.locked():
        threading.Thread(target=work, daemon=True).start()
    return redirect(url_for("index"))


@app.post("/ship/<int:sale_id>")
def ship(sale_id: int):
    sales.mark_shipped(sale_id)
    return redirect(url_for("index"))
