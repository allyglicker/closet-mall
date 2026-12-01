"""Loads config.yaml + .env. Every agent reads its settings from here."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
INBOX_DIR = ROOT / "inbox"          # drop a folder of photos per item here
PROFILE_DIR = DATA_DIR / "chrome-profile"  # dedicated Chrome profile you log into once
DB_PATH = DATA_DIR / "vinted.db"

load_dotenv(ROOT / ".env")


@dataclass
class AgentSwitch:
    """auto_post=False -> the agent drafts actions into the approval queue.
    auto_post=True  -> the agent performs actions on Vinted itself."""
    auto_post: bool = False


@dataclass
class Config:
    region: str = "US"
    base_url: str = "https://www.vinted.com"
    currency: str = "USD"
    model: str = "claude-opus-5-5"
    seller_fee_pct: float = 0.0  # Vinted US currently charges sellers no fee; buyer pays protection fee
    # global kill switch: forces every agent back to draft+approve
    kill_switch: bool = False
    listing: AgentSwitch = field(default_factory=AgentSwitch)
    messaging: AgentSwitch = field(default_factory=AgentSwitch)
    account: AgentSwitch = field(default_factory=AgentSwitch)
    # human pacing
    min_delay_s: float = 4.0
    max_delay_s: float = 12.0
    max_listings_per_day: int = 5
    max_messages_per_hour: int = 15
    quiet_hours: tuple[int, int] = (23, 8)  # no posting between 11pm and 8am local
    # pricing / account rules
    max_discount_pct_without_asking: float = 15.0
    price_drop_after_days: int = 14
    price_drop_pct: float = 10.0
    never_below_floor: bool = True

    def auto(self, agent: str) -> bool:
        if self.kill_switch:
            return False
        return getattr(self, agent).auto_post


def load_config() -> Config:
    path = ROOT / "config.yaml"
    raw = yaml.safe_load(path.read_text()) if path.exists() else {}
    raw = raw or {}
    cfg = Config()
    for key, value in raw.items():
        if key in ("listing", "messaging", "account"):
            setattr(cfg, key, AgentSwitch(**(value or {})))
        elif key == "quiet_hours":
            cfg.quiet_hours = tuple(value)
        elif hasattr(cfg, key):
            setattr(cfg, key, value)
    DATA_DIR.mkdir(exist_ok=True)
    INBOX_DIR.mkdir(exist_ok=True)
    return cfg
