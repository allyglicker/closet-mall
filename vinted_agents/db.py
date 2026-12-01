"""SQLite store shared by all agents: items, approval queue, conversations, sales, action log."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    folder TEXT UNIQUE,              -- inbox/<folder> with the photos
    status TEXT DEFAULT 'new',       -- new > cataloged > priced > drafted > listed > sold > shipped
    brand TEXT, category TEXT, size TEXT, color TEXT, material TEXT,
    condition TEXT,                  -- Vinted condition label
    notes TEXT,                      -- your notes + flaws
    attributes TEXT,                 -- JSON from the intake agent
    list_price REAL, floor_price REAL, price_reasoning TEXT, comps TEXT,
    title TEXT, description TEXT,
    vinted_item_id TEXT, vinted_url TEXT,
    cost_basis REAL DEFAULT 0,       -- what you paid, for profit tracking
    listed_at TEXT, last_price_change_at TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS queue (            -- approval queue for drafted actions
    id INTEGER PRIMARY KEY,
    agent TEXT, action TEXT,                  -- e.g. listing/post_listing, messaging/send_reply
    item_id INTEGER, payload TEXT,            -- JSON
    summary TEXT,
    status TEXT DEFAULT 'pending',            -- pending > approved > done | rejected | failed
    error TEXT,
    created_at TEXT, decided_at TEXT
);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,             -- Vinted conversation id
    item_id INTEGER, buyer TEXT,
    last_seen_message_id TEXT,
    escalated INTEGER DEFAULT 0,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY,
    item_id INTEGER, vinted_order_id TEXT UNIQUE,
    buyer TEXT, sale_price REAL, fees REAL DEFAULT 0,
    shipping_status TEXT DEFAULT 'to_ship',   -- to_ship > shipped > delivered > completed
    sold_at TEXT, shipped_at TEXT
);
CREATE TABLE IF NOT EXISTS action_log (
    id INTEGER PRIMARY KEY,
    agent TEXT, action TEXT, item_id INTEGER, detail TEXT,
    performed_on_vinted INTEGER, at TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.executescript(SCHEMA)


def get_item(item_id: int) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        return dict(row) if row else None


def items_with_status(*statuses: str) -> list[dict]:
    marks = ",".join("?" * len(statuses))
    with connect() as c:
        return [dict(r) for r in c.execute(f"SELECT * FROM items WHERE status IN ({marks}) ORDER BY id", statuses)]


def update_item(item_id: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE items SET {cols} WHERE id=?", (*fields.values(), item_id))


def enqueue(agent: str, action: str, payload: dict, summary: str, item_id: int | None = None) -> int:
    with connect() as c:
        cur = c.execute(
            "INSERT INTO queue(agent, action, item_id, payload, summary, created_at) VALUES (?,?,?,?,?,?)",
            (agent, action, item_id, json.dumps(payload), summary, now()),
        )
        return cur.lastrowid


def log_action(agent: str, action: str, detail: str, item_id: int | None = None, on_vinted: bool = False) -> None:
    with connect() as c:
        c.execute(
            "INSERT INTO action_log(agent, action, item_id, detail, performed_on_vinted, at) VALUES (?,?,?,?,?,?)",
            (agent, action, item_id, detail, int(on_vinted), now()),
        )


def count_actions_since(action: str, since_iso: str) -> int:
    with connect() as c:
        return c.execute(
            "SELECT COUNT(*) FROM action_log WHERE action=? AND performed_on_vinted=1 AND at>=?",
            (action, since_iso),
        ).fetchone()[0]
