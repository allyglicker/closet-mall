"""SQLite store shared by all agents."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DB_PATH, load_config

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    folder TEXT UNIQUE,              -- inbox/<folder> with the photos
    status TEXT DEFAULT 'new',       -- cataloged > priced > ready > listed > sold > shipped
    brand TEXT, category TEXT, size TEXT, color TEXT, material TEXT,
    condition TEXT, notes TEXT,
    attributes TEXT,                 -- JSON from the intake agent
    list_price REAL, floor_price REAL, price_reasoning TEXT,
    title TEXT, description TEXT,
    vinted_url TEXT,
    cost_basis REAL DEFAULT 0,       -- what you paid, for profit
    listed_at TEXT, last_price_change_at TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY,
    item_id INTEGER, buyer TEXT, sale_price REAL, fees REAL DEFAULT 0,
    shipping_status TEXT DEFAULT 'to_ship',   -- to_ship > shipped
    sold_at TEXT, shipped_at TEXT
);
CREATE TABLE IF NOT EXISTS chats (            -- buyer messages you pasted + the drafted reply
    id INTEGER PRIMARY KEY,
    item_id INTEGER, buyer TEXT, buyer_message TEXT, offer REAL,
    draft TEXT, decision TEXT, counter_price REAL, needs_you TEXT,
    at TEXT
);
CREATE TABLE IF NOT EXISTS action_log (
    id INTEGER PRIMARY KEY, agent TEXT, action TEXT, item_id INTEGER, detail TEXT, at TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    load_config()  # makes sure data/ exists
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


def log_action(agent: str, action: str, detail: str, item_id: int | None = None) -> None:
    with connect() as c:
        c.execute("INSERT INTO action_log(agent, action, item_id, detail, at) VALUES (?,?,?,?,?)",
                  (agent, action, item_id, detail, now()))
