"""SALES TRACKER — pulls sold orders from Vinted, matches them to items, tracks shipping and profit."""
from __future__ import annotations

from .. import db
from ..browser import vinted
from ..browser.session import browser
from ..config import load_config


def sync() -> int:
    cfg = load_config()
    new = 0
    with browser() as (_, page):
        orders = vinted.get_sold_orders(page)
    for o in orders:
        with db.connect() as c:
            if c.execute("SELECT 1 FROM sales WHERE vinted_order_id=?", (o["order_id"],)).fetchone():
                continue
            item = c.execute("SELECT id FROM items WHERE vinted_item_id=?", (o["vinted_item_id"],)).fetchone()
            item_id = item["id"] if item else None
            fees = round((o["price"] or 0) * cfg.seller_fee_pct / 100, 2)
            c.execute("""INSERT INTO sales(item_id, vinted_order_id, sale_price, fees, sold_at)
                         VALUES (?,?,?,?,?)""", (item_id, o["order_id"], o["price"], fees, o["date"] or db.now()))
            if item_id:
                c.execute("UPDATE items SET status='sold' WHERE id=?", (item_id,))
        new += 1
        print(f"  💰 new sale: {o['title']} — ${o['price']}")
    return new


def mark_shipped(sale_id: int) -> None:
    with db.connect() as c:
        c.execute("UPDATE sales SET shipping_status='shipped', shipped_at=? WHERE id=?", (db.now(), sale_id))
        row = c.execute("SELECT item_id FROM sales WHERE id=?", (sale_id,)).fetchone()
        if row and row["item_id"]:
            c.execute("UPDATE items SET status='shipped' WHERE id=?", (row["item_id"],))


def summary() -> dict:
    with db.connect() as c:
        totals = dict(c.execute("""
            SELECT COUNT(*) AS sold, COALESCE(SUM(s.sale_price),0) AS revenue, COALESCE(SUM(s.fees),0) AS fees,
                   COALESCE(SUM(i.cost_basis),0) AS cost,
                   AVG(julianday(s.sold_at) - julianday(i.listed_at)) AS avg_days_to_sell
            FROM sales s LEFT JOIN items i ON i.id = s.item_id""").fetchone())
        totals["profit"] = round(totals["revenue"] - totals["fees"] - totals["cost"], 2)
        totals["by_brand"] = [dict(r) for r in c.execute("""
            SELECT COALESCE(i.brand,'?') AS brand, COUNT(*) AS n, SUM(s.sale_price) AS revenue
            FROM sales s LEFT JOIN items i ON i.id = s.item_id GROUP BY 1 ORDER BY revenue DESC""")]
        totals["to_ship"] = [dict(r) for r in c.execute("""
            SELECT s.id, s.sale_price, s.sold_at, i.title, i.folder FROM sales s LEFT JOIN items i ON i.id=s.item_id
            WHERE s.shipping_status='to_ship' ORDER BY s.sold_at""")]
        totals["pipeline"] = {r["status"]: r["n"] for r in c.execute(
            "SELECT status, COUNT(*) AS n FROM items GROUP BY status")}
    return totals
