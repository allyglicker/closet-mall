"""Loads config.yaml + .env."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
INBOX_DIR = ROOT / "inbox"   # one folder of photos per item
DB_PATH = DATA_DIR / "vinted.db"

load_dotenv(ROOT / ".env")


@dataclass
class Config:
    currency: str = "USD"
    model: str = "claude-opus-5-5"
    seller_fee_pct: float = 0.0             # Vinted US charges sellers no fee right now
    max_discount_pct_without_asking: float = 15.0
    price_drop_after_days: int = 14
    price_drop_pct: float = 10.0
    stale_after_days: int = 45              # suggest retaking photos / relisting


def load_config() -> Config:
    path = ROOT / "config.yaml"
    raw = (yaml.safe_load(path.read_text()) if path.exists() else None) or {}
    cfg = Config(**{k: v for k, v in raw.items() if hasattr(Config, k)})
    DATA_DIR.mkdir(exist_ok=True)
    INBOX_DIR.mkdir(exist_ok=True)
    return cfg
