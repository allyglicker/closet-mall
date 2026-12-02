"""PRICING AGENT — researches sold prices and sets a list price + a floor price (lowest you'll accept).

Signals:
  * SOLD prices on eBay / Poshmark / Mercari / Depop via web search (what buyers actually pay)
  * condition, brand, flaws from the intake agent
  * YOUR OWN history: what similar items sold for on Vinted, and how fast
"""
from __future__ import annotations

import json

from anthropic import beta_tool

from .. import db
from ..llm import run_agent

SYSTEM = """You are a pricing analyst for a Vinted (US, USD) clothing reseller.
Goal: price to sell within ~2-3 weeks at the best realistic price, not the highest asking price you see.

Process:
1. Use web_search to find SOLD/completed prices for the same or very similar item
   (e.g. "<brand> <item> <size> sold" on eBay, Poshmark, Mercari, Depop). Asking prices are not sold prices.
2. Call get_my_sales_history to see what this seller's similar items sold for on Vinted and how fast.
3. Vinted buyers expect lower prices than eBay/Poshmark (no seller fees, casual buyers), so price at or a bit
   below the middle of sold comps. Adjust for condition and flaws.
   Leave ~10-15% room above the floor for offers, since Vinted buyers make offers constantly.
4. Call submit_price exactly once. floor_price is the lowest offer the seller should accept without thinking twice."""


def run(item_ids: list[int] | None = None) -> None:
    items = [db.get_item(i) for i in item_ids] if item_ids else db.items_with_status("cataloged")
    if not items:
        print("  nothing to price")
    for item in items:
        _price_one(item)


def _price_one(item: dict) -> None:
    attrs = json.loads(item["attributes"] or "{}")
    result: dict = {}

    @beta_tool
    def get_my_sales_history(brand: str) -> str:
        """Past Vinted sales from this seller, filtered by brand (use '' for all). Includes days-to-sell.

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
        return json.dumps([dict(r) for r in rows])

    @beta_tool
    def submit_price(list_price: float, floor_price: float, reasoning: str, confidence: str) -> str:
        """Submit the final price decision. Call exactly once.

        Args:
            list_price: Asking price in USD.
            floor_price: Lowest offer to accept, in USD.
            reasoning: 2-4 sentences citing the sold comps that drove the number.
            confidence: low, medium, or high.
        """
        if floor_price > list_price:
            return "floor_price must be <= list_price; resubmit."
        result.update(list_price=round(list_price), floor_price=round(floor_price),
                      reasoning=reasoning, confidence=confidence)
        return "saved"

    prompt = (f"Price this item.\n{json.dumps(attrs, indent=2)}\n"
              f"Owner notes: {item['notes'] or '(none)'}\nOwner paid: ${item['cost_basis'] or 0}")
    run_agent(SYSTEM, prompt,
              tools=[get_my_sales_history, submit_price,
                     {"type": "web_search_20260209", "name": "web_search", "max_uses": 6}],
              effort="high")

    if not result:
        print(f"  #{item['id']}: pricing agent didn't submit a price, so it stays cataloged")
        return
    # re-pricing an item that's already listed shouldn't send it back through the pipeline
    status = "priced" if item["status"] in ("new", "cataloged") else item["status"]
    db.update_item(item["id"], status=status, list_price=result["list_price"], floor_price=result["floor_price"],
                   price_reasoning=f"[{result['confidence']} confidence] {result['reasoning']}")
    db.log_action("pricing", "set_price", json.dumps(result), item["id"])
    print(f"  #{item['id']}: list ${result['list_price']}  floor ${result['floor_price']}  ({result['confidence']})")
