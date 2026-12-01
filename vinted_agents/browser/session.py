"""Real (visible) Chrome with a dedicated profile you log into once, plus human pacing + rate limits."""
from __future__ import annotations

import random
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from playwright.sync_api import BrowserContext, Page, sync_playwright

from ..config import PROFILE_DIR, load_config
from ..db import count_actions_since
from .selectors import SELECTORS


class RateLimited(Exception):
    pass


class SelectorMissing(Exception):
    pass


def human_pause(short: bool = False) -> None:
    cfg = load_config()
    lo, hi = (1.0, 3.0) if short else (cfg.min_delay_s, cfg.max_delay_s)
    time.sleep(random.uniform(lo, hi))


def in_quiet_hours() -> bool:
    start, end = load_config().quiet_hours
    h = datetime.now().hour
    return (h >= start or h < end) if start > end else (start <= h < end)


def check_rate(action: str) -> None:
    """Refuse to act if we'd go over the daily/hourly caps or it's the middle of the night."""
    cfg = load_config()
    if in_quiet_hours():
        raise RateLimited("quiet hours - nothing gets posted right now")
    utc = datetime.now(timezone.utc)
    if action == "post_listing":
        since = (utc - timedelta(days=1)).isoformat(timespec="seconds")
        if count_actions_since(action, since) >= cfg.max_listings_per_day:
            raise RateLimited(f"already posted {cfg.max_listings_per_day} listings in the last 24h")
    if action in ("send_reply", "accept_offer", "counter_offer", "decline_offer"):
        since = (utc - timedelta(hours=1)).isoformat(timespec="seconds")
        total = sum(count_actions_since(a, since) for a in ("send_reply", "accept_offer", "counter_offer", "decline_offer"))
        if total >= cfg.max_messages_per_hour:
            raise RateLimited(f"already sent {cfg.max_messages_per_hour} messages this hour")


@contextmanager
def browser():
    """Yields (context, page). Uses installed Google Chrome, visible window, persistent profile."""
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx: BrowserContext = p.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            channel="chrome",
            headless=False,
            viewport={"width": 1366, "height": 900},
            locale="en-US",
            timezone_id="America/New_York",
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            yield ctx, page
        finally:
            ctx.close()


def find(page: Page, key: str, timeout_ms: int = 8000):
    """First visible/attached element matching any candidate selector for `key`."""
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        for sel in SELECTORS[key]:
            loc = page.locator(sel).first
            try:
                # file inputs are usually hidden behind a styled button, so only need to exist
                if loc.count() and (key == "photo_input" or loc.is_visible()):
                    return loc
            except Exception:
                continue
        time.sleep(0.4)
    raise SelectorMissing(f"Couldn't find '{key}' on {page.url}. Run `doctor` and update browser/selectors.py.")


def human_type(locator, text: str) -> None:
    locator.click()
    human_pause(short=True)
    locator.fill("")
    locator.press_sequentially(text, delay=random.randint(35, 110))


def goto(page: Page, url: str) -> None:
    page.goto(url, wait_until="domcontentloaded")
    human_pause(short=True)
