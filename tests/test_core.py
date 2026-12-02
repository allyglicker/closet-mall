"""Offline tests: no Claude API calls, no Vinted. Run with `pytest`."""
from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pytest

from vinted_agents import db
from vinted_agents.agents import account, listing, messaging, sales


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    """Point the database and inbox at a temp folder for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    import vinted_agents.agents.intake as intake
    import vinted_agents.dashboard.app as dash
    monkeypatch.setattr(intake, "INBOX_DIR", inbox)
    monkeypatch.setattr(dash, "INBOX_DIR", inbox)
    db.init_db()
    return tmp_path


def add_item(**kw) -> int:
    row = dict(folder="levis", status="ready", brand="Levi's", category="Women > Jeans", size="W27",
               condition="Very good", title="Levi's 501 W27", description="Classic jeans", list_price=34.0,
               floor_price=26.0, attributes="{}", cost_basis=8.0, created_at=db.now())
    row.update(kw)
    with db.connect() as c:
        cur = c.execute(f"INSERT INTO items({','.join(row)}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
        return cur.lastrowid


def days_ago(n: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=n)).isoformat(timespec="seconds")


# ---------------------------------------------------------------- sales / Ruby
def test_sale_lifecycle_and_profit():
    item = add_item()
    listing.mark_posted(item)
    assert db.get_item(item)["status"] == "listed"
    sales.mark_sold(item, 30.0, "jane")
    s = sales.summary()
    assert (s["sold"], s["revenue"], s["profit"]) == (1, 30.0, 22.0)  # 30 - 8 paid
    assert len(s["to_ship"]) == 1
    sales.mark_shipped(s["to_ship"][0]["id"])
    assert db.get_item(item)["status"] == "shipped"
    assert sales.summary()["to_ship"] == []


# ---------------------------------------------------------------- account / Dottie
def test_price_drop_suggestion_respects_floor():
    item = add_item(status="listed", list_price=27.0, floor_price=26.0,
                    listed_at=days_ago(20), last_price_change_at=days_ago(20))
    tips = account.suggestions()
    assert tips[0]["kind"] == "price_drop"
    assert tips[0]["new_price"] == 26.0  # 10% drop would be 24, clamped to floor
    account.apply_price_drop(item, 26.0)
    assert account.suggestions() == []  # just changed, nothing to suggest


def test_no_drop_suggested_when_already_at_floor():
    add_item(status="listed", list_price=26.0, floor_price=26.0, listed_at=days_ago(20), last_price_change_at=days_ago(20))
    assert account.suggestions() == []


def test_stale_listing_flagged():
    add_item(status="listed", listed_at=days_ago(60), last_price_change_at=days_ago(1))
    assert account.suggestions()[0]["kind"] == "stale"


# ---------------------------------------------------------------- messaging / Coco guardrails
def fake_draft(**kw):
    def _structured(system, prompt, schema, effort="medium"):
        base = dict(reply="Hi! Thanks for your offer", offer_decision="none", counter_price=None, needs_you="")
        base.update(kw)
        return schema(**base)
    return _structured


def test_never_accepts_below_floor(monkeypatch):
    item = add_item()
    monkeypatch.setattr(messaging, "structured", fake_draft(offer_decision="accept"))
    out = messaging.draft_reply(item, "would you take 20?", offer=20.0)
    assert out["offer_decision"] == "counter" and out["counter_price"] == 26.0
    assert "floor" in out["needs_you"]


def test_counter_raised_to_floor(monkeypatch):
    item = add_item()
    monkeypatch.setattr(messaging, "structured", fake_draft(offer_decision="counter", counter_price=22.0))
    assert messaging.draft_reply(item, "22?", offer=18.0)["counter_price"] == 26.0


@pytest.mark.parametrize("bad", ["Venmo me instead", "text me 404-555-1234", "email me at a@b.com", "pay outside vinted"])
def test_off_platform_contact_is_stripped(monkeypatch, bad):
    item = add_item()
    monkeypatch.setattr(messaging, "structured", fake_draft(reply=f"Sure! {bad}"))
    out = messaging.draft_reply(item, "can I pay another way?")
    assert out["needs_you"] and "[removed]" in out["reply"]


def test_normal_reply_passes_through(monkeypatch):
    item = add_item()
    monkeypatch.setattr(messaging, "structured", fake_draft(reply="Yes, still available!"))
    out = messaging.draft_reply(item, "is this available?")
    assert out["reply"] == "Yes, still available!" and out["needs_you"] == ""


# ---------------------------------------------------------------- dashboard
@pytest.fixture
def client():
    from vinted_agents.dashboard.app import app
    app.config["TESTING"] = True
    return app.test_client()


def test_mall_renders_empty_and_with_items(client):
    assert client.get("/").status_code == 200
    add_item()
    add_item(folder="x", status="listed", listed_at=db.now(), last_price_change_at=db.now())
    r = client.get("/")
    assert r.status_code == 200 and b"Levi&#39;s 501 W27" in r.data


def test_upload_creates_item_folder(client, tmp_store):
    jpg = b"\xff\xd8\xff\xe0" + b"0" * 200  # tiny fake jpeg; small files aren't converted
    r = client.post("/upload", data={"back": "tilly", "name": "Cute Top!", "cost": "5", "notes": "tiny mark",
                                     "photos": [(io.BytesIO(jpg), "a.jpg")]}, content_type="multipart/form-data")
    assert r.status_code == 302
    folder = tmp_store / "inbox" / "cute-top"
    assert (folder / "01.jpg").exists()
    assert (folder / "notes.txt").read_text() == "cost: 5\ntiny mark"


def test_upload_rejects_non_images(client, tmp_store):
    r = client.post("/upload", data={"back": "tilly", "photos": [(io.BytesIO(b"x"), "doc.pdf")]},
                    content_type="multipart/form-data")
    assert "err=" in r.headers["Location"]
    assert list((tmp_store / "inbox").iterdir()) == []


def test_photo_route_blocks_path_traversal(client):
    item = add_item()
    assert client.get(f"/photo/{item}/..%2F..%2F.env").status_code == 404


def test_terminal_token_is_long_and_random():
    # The token/Origin rejection itself needs a live websocket server; see issue for an integration test.
    from vinted_agents.dashboard import terminal
    assert len(terminal.TOKEN) >= 32
