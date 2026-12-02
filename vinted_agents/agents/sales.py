"""SALES TRACKER — records sales, tracks shipping, revenue, profit and what sells best."""
from __future__ import annotations

from .. import db
from ..config import load_config


def mark_sold(item_id: int, price: float, buyer: str = "") -> None:
    fees = round(price * load_config().seller_fee_pct / 100, 2)
    with db.connect() as c:
        c.execute("INSERT INTO sales(item_id, buyer, sale_price, fees, sold_at) VALUES (?,?,?,?,?)",
                  (item_id, buyer, price, fees, db.now()))
        c.execute("UPDATE items SET status='sold' WHERE id=?", (item_id,))
    db.log_action("sales", "sold", f"${price}", item_id)


def mark_shipped(sale_id: int) -> None:
    with db.connect() as c:
        c.execute("UPDATE sales SET shipping_status='shipped', shipped_at=? WHERE id=?", (db.now(), sale_id))
        row = c.execute("SELECT item_id FROM sales WHERE id=?", (sale_id,)).fetchone()
        if row and row["item_id"]:
            c.execute("UPDATE items SET status='shipped' WHERE id=?", (row["item_id"],))


def summary() -> dict:
    with db.connect() as c:
        t = dict(c.execute("""
            SELECT COUNT(*) AS sold, COALESCE(SUM(s.sale_price),0) AS revenue, COALESCE(SUM(s.fees),0) AS fees,
                   COALESCE(SUM(i.cost_basis),0) AS cost,
                   AVG(julianday(s.sold_at) - julianday(i.listed_at)) AS avg_days_to_sell
            FROM sales s LEFT JOIN items i ON i.id = s.item_id""").fetchone())
        t["profit"] = round(t["revenue"] - t["fees"] - t["cost"], 2)
        t["by_brand"] = [dict(r) for r in c.execute("""
            SELECT COALESCE(i.brand,'?') AS brand, COUNT(*) AS n, SUM(s.sale_price) AS revenue
            FROM sales s LEFT JOIN items i ON i.id = s.item_id GROUP BY 1 ORDER BY revenue DESC""")]
        t["to_ship"] = [dict(r) for r in c.execute("""
            SELECT s.id, s.sale_price, s.buyer, s.sold_at, i.title, i.folder FROM sales s
            LEFT JOIN items i ON i.id=s.item_id WHERE s.shipping_status='to_ship' ORDER BY s.sold_at""")]
        t["recent"] = [dict(r) for r in c.execute("""
            SELECT s.*, i.title FROM sales s LEFT JOIN items i ON i.id=s.item_id ORDER BY s.sold_at DESC LIMIT 20""")]
        t["pipeline"] = {r["status"]: r["n"] for r in c.execute("SELECT status, COUNT(*) AS n FROM items GROUP BY status")}
    return t
