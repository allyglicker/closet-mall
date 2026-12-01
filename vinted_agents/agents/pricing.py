"""PRICING AGENT — researches comps and sets a list price + a floor price (lowest you'll accept).

Signals it uses:
  * active Vinted listings for the same item (your competition) — favourites/views show demand
  * sold prices on other resale sites via web search (Vinted doesn't publish sold prices)
  * condition, brand, flaws from the intake agent
  * YOUR OWN history: what similar items actually sold for, and how fast
"""
from __future__ import annotations

import json

from anthropic import beta_tool

from .. import db
from ..browser.session import browser
from ..browser import vinted
from ..llm import run_agent

SYSTEM = """You are a pricing analyst for a Vinted (US, USD) clothing reseller.
Goal: price to sell within ~2-3 weeks at the best realistic price — not the highest asking price you see.

Process:
1. Call search_vinted_comps with 1-3 queries (brand + item type + size, then broader if few results).
2. Use web_search to find SOLD prices (eBay sold listings, Poshmark, Depop, Mercari) for the same or very similar item.
3. Call get_my_sales_history to see what this seller's similar items sold for.
4. Weigh: active listings are asking prices (usually above what sells); sold prices are the truth.
   Adjust for condition and flaws. Leave ~10-15% room above the floor for offers — Vinted buyers make offers constantly.
5. Call submit_price exactly once. floor_price is the lowest offer the messaging agent may accept on its own."""


def run(item_ids: list[int] | None = None) -> None:
    items = [db.get_item(i) for i in item_ids] if item_ids else db.items_with_status("cataloged")
    if not items:
        print("  nothing to price")
        return
    with browser() as (_, page):
        for item in items:
            _price_one(page, item)


def _price_one(page, item: dict) -> None:
    attrs = json.loads(item["attributes"] or "{}")
    result: dict = {}
    comps_seen: list[dict] = []

    @beta_tool
    def search_vinted_comps(query: str) -> str:
        """Search active Vinted US listings. Returns title, price, size, condition, favourites, views.

        Args:
            query: Search text, e.g. 'Free People knit sweater M'.
        """
        try:
            rows = vinted.search_comps(page, query)
        except Exception as e:
            return f"search failed: {e}"
        comps_seen.extend(rows)
        return json.dumps(rows)

    @beta_tool
    def get_my_sales_history(brand: str) -> str:
        """Past sales from this seller, filtered by brand (use '' for all). Includes days-to-sell.

        Args:
            brand: Brand name to filter by, or empty string for all sales.
        """
        with db.connect() as c:
            rows = c.execute(
                """SELECT i.brand, i.category, i.condition, i.list_price, s.sale_price,
                   CAST(julianday(s.sold_at) - julianday(i.listed_at) AS INT) AS days_to_sell
                   FROM sales s JOIN items i ON i.id = s.item_id
                   WHERE (? = '' OR lower(i.brand) = lower(?)) ORDER BY s.sold_at DESC LIMIT 25""",
                (brand, brand)).fetchall()
        return json.dumps([dict(r) for r in rows]) or "[]"

    @beta_tool
    def submit_price(list_price: float, floor_price: float, reasoning: str, confidence: str) -> str:
        """Submit the final price decision. Call exactly once.

        Args:
            list_price: Asking price in USD.
            floor_price: Lowest price to accept without asking the owner, in USD.
            reasoning: 2-4 sentences citing the comps that drove the number.
            confidence: low, medium, or high.
        """
        if floor_price > list_price:
            return "floor_price must be <= list_price; resubmit."
        result.update(list_price=round(list_price, 2), floor_price=round(floor_price, 2),
                      reasoning=reasoning, confidence=confidence)
        return "saved"

    prompt = (f"Price this item.\n{json.dumps(attrs, indent=2)}\n"
              f"Owner notes: {item['notes'] or '(none)'}\nOwner paid: ${item['cost_basis'] or 0}")
    run_agent(SYSTEM, prompt,
              tools=[search_vinted_comps, get_my_sales_history, submit_price,
                     {"type": "web_search_20260209", "name": "web_search", "max_uses": 5}],
              effort="high")

    if not result:
        print(f"  #{item['id']}: pricing agent didn't submit a price — left as cataloged")
        return
    db.update_item(item["id"], status="priced", list_price=result["list_price"], floor_price=result["floor_price"],
                   price_reasoning=f"[{result['confidence']}] {result['reasoning']}",
                   comps=json.dumps(comps_seen[:40]))
    db.log_action("pricing", "set_price", json.dumps(result), item["id"])
    print(f"  #{item['id']}: list ${result['list_price']}  floor ${result['floor_price']}  ({result['confidence']})")
