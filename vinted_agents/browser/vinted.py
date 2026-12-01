"""Everything the agents can do on Vinted.

Reads go through the same JSON endpoints Vinted's own web app calls, run from inside your
logged-in page (more stable than scraping HTML). Writes click through the real UI with
human pacing. Every write calls check_rate() first.

The response shapes of Vinted's internal endpoints aren't documented and change, so the
parsers below are deliberately defensive. If one comes back empty, run `doctor --api`.
"""
from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Page

from ..config import DATA_DIR, load_config
from .session import check_rate, find, goto, human_pause, human_type

_FETCH_JS = """async ([path, params]) => {
  const url = new URL(path, location.origin);
  for (const [k, v] of Object.entries(params || {})) url.searchParams.set(k, v);
  const r = await fetch(url, {credentials: 'include', headers: {'Accept': 'application/json'}});
  if (!r.ok) throw new Error(path + ' -> HTTP ' + r.status);
  return await r.json();
}"""


def base() -> str:
    return load_config().base_url


def _ensure_on_site(page: Page) -> None:
    if not page.url.startswith(base()):
        goto(page, base())


def api_get(page: Page, path: str, params: dict | None = None) -> dict:
    _ensure_on_site(page)
    return page.evaluate(_FETCH_JS, [path, {k: str(v) for k, v in (params or {}).items()}])


def _price(p) -> float | None:
    if p is None:
        return None
    if isinstance(p, dict):
        p = p.get("amount")
    try:
        return float(str(p).replace(",", "."))
    except ValueError:
        return None


def screenshot(page: Page, name: str) -> str:
    out = DATA_DIR / "screenshots"
    out.mkdir(exist_ok=True)
    path = out / f"{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return str(path)


# ---------------------------------------------------------------- reads

def is_logged_in(page: Page) -> bool:
    goto(page, base())
    try:
        find(page, "logged_in_marker", timeout_ms=5000)
        return True
    except Exception:
        return False


def search_comps(page: Page, query: str, limit: int = 30) -> list[dict]:
    """Active Vinted listings matching `query` (what you're competing against)."""
    data = api_get(page, "/api/v2/catalog/items", {"search_text": query, "per_page": limit, "order": "relevance"})
    out = []
    for it in data.get("items", [])[:limit]:
        out.append({
            "title": it.get("title"),
            "price": _price(it.get("price")),
            "brand": it.get("brand_title"),
            "size": it.get("size_title"),
            "condition": it.get("status"),
            "favourites": it.get("favourite_count"),
            "views": it.get("view_count"),
            "url": it.get("url"),
        })
    return out


def get_inbox(page: Page, per_page: int = 20) -> list[dict]:
    data = api_get(page, "/api/v2/inbox", {"page": 1, "per_page": per_page})
    out = []
    for c in data.get("conversations", []):
        out.append({
            "id": str(c.get("id")),
            "unread": bool(c.get("unread")),
            "buyer": (c.get("opposite_user") or {}).get("login"),
            "preview": c.get("description"),
            "updated_at": c.get("updated_at"),
        })
    return out


def get_conversation(page: Page, conv_id: str) -> dict:
    conv = api_get(page, f"/api/v2/conversations/{conv_id}").get("conversation", {})
    other = conv.get("opposite_user") or {}
    tx = conv.get("transaction") or {}
    messages = []
    for m in conv.get("messages", []):
        ent = m.get("entity") or {}
        kind = m.get("entity_type", "message")
        text = ent.get("body") or ent.get("title") or ent.get("subtitle") or ""
        if "offer" in kind and ent.get("price"):
            text = f"[OFFER {_price(ent.get('price'))}] {text}".strip()
        messages.append({
            "id": str(m.get("id") or ent.get("id") or ""),
            "kind": kind,
            "from_buyer": ent.get("user_id") == other.get("id") if ent.get("user_id") else None,
            "text": text,
            "at": m.get("created_at_ts") or m.get("created_at"),
        })
    return {
        "id": str(conv_id),
        "buyer": other.get("login"),
        "buyer_feedback": other.get("feedback_reputation"),
        "vinted_item_id": str(tx.get("item_id") or (conv.get("item") or {}).get("id") or ""),
        "transaction_status": tx.get("status_title") or tx.get("status"),
        "offer_price": _price(tx.get("offer_price")),
        "messages": messages,
    }


def get_sold_orders(page: Page) -> list[dict]:
    data = api_get(page, "/api/v2/my_orders", {"type": "sold", "status": "all", "per_page": 50})
    out = []
    for o in data.get("my_orders", data.get("orders", [])):
        out.append({
            "order_id": str(o.get("transaction_id") or o.get("id")),
            "title": o.get("title"),
            "price": _price(o.get("price")),
            "status": o.get("status") or o.get("transaction_user_status"),
            "date": o.get("date") or o.get("created_at"),
            "vinted_item_id": str(o.get("item_id") or ""),
        })
    return out


def get_my_items(page: Page, user_id: str) -> list[dict]:
    data = api_get(page, f"/api/v2/wardrobe/{user_id}/items", {"per_page": 96, "order": "relevance"})
    return [{"vinted_item_id": str(i.get("id")), "title": i.get("title"), "price": _price(i.get("price")),
             "favourites": i.get("favourite_count"), "views": i.get("view_count"),
             "is_closed": i.get("is_closed")} for i in data.get("items", [])]


def current_user_id(page: Page) -> str:
    return str(api_get(page, "/api/v2/users/current").get("user", {}).get("id"))


# ---------------------------------------------------------------- writes

def _pick_option(page: Page, field_key: str, *labels: str) -> None:
    """Open a dropdown and click through options by visible text (e.g. Women > Tops > T-shirts)."""
    find(page, field_key).click()
    human_pause(short=True)
    for label in labels:
        page.get_by_text(label, exact=True).first.click()
        human_pause(short=True)


def post_listing(page: Page, item: dict, photos: list[Path]) -> dict:
    check_rate("post_listing")
    goto(page, f"{base()}/items/new")
    try:
        find(page, "photo_input").set_input_files([str(p) for p in photos[:20]])
        human_pause()
        human_type(find(page, "title_input"), item["title"])
        human_pause(short=True)
        human_type(find(page, "description_input"), item["description"])
        human_pause(short=True)
        _pick_option(page, "category_field", *[s.strip() for s in item["category"].split(">")])
        if item.get("brand"):
            find(page, "brand_field").click()
            human_type(find(page, "brand_search"), item["brand"])
            human_pause(short=True)
            page.get_by_text(item["brand"], exact=True).first.click()
        if item.get("size"):
            _pick_option(page, "size_field", item["size"])
        _pick_option(page, "condition_field", item["condition"])
        human_type(find(page, "price_input"), f"{item['list_price']:.2f}".rstrip("0").rstrip("."))
        human_pause()
        find(page, "upload_submit").click()
        page.wait_for_url(re.compile(r"/items/\d+"), timeout=60000)
    except Exception as e:
        shot = screenshot(page, f"post_failed_item{item['id']}")
        raise RuntimeError(f"Listing failed ({e}). Screenshot: {shot}") from e
    vid = re.search(r"/items/(\d+)", page.url).group(1)
    return {"vinted_item_id": vid, "vinted_url": page.url}


def _open_conversation(page: Page, conv_id: str) -> None:
    goto(page, f"{base()}/inbox/{conv_id}")
    human_pause()


def send_reply(page: Page, conv_id: str, text: str) -> None:
    check_rate("send_reply")
    _open_conversation(page, conv_id)
    human_type(find(page, "message_input"), text)
    human_pause(short=True)
    find(page, "message_send").click()
    human_pause(short=True)


def accept_offer(page: Page, conv_id: str) -> None:
    check_rate("accept_offer")
    _open_conversation(page, conv_id)
    find(page, "offer_accept").click()
    human_pause(short=True)


def decline_offer(page: Page, conv_id: str) -> None:
    check_rate("decline_offer")
    _open_conversation(page, conv_id)
    find(page, "offer_decline").click()
    human_pause(short=True)


def counter_offer(page: Page, conv_id: str, price: float) -> None:
    check_rate("counter_offer")
    _open_conversation(page, conv_id)
    find(page, "offer_counter").click()
    human_pause(short=True)
    human_type(find(page, "offer_price_input"), f"{price:.2f}")
    find(page, "offer_submit").click()
    human_pause(short=True)


def change_price(page: Page, vinted_item_id: str, new_price: float) -> None:
    check_rate("change_price")
    goto(page, f"{base()}/items/{vinted_item_id}/edit")
    human_type(find(page, "price_input"), f"{new_price:.2f}")
    human_pause()
    find(page, "edit_save_button").click()
    human_pause()
