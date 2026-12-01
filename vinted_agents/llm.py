"""Thin wrapper around the Anthropic SDK shared by every agent."""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from .config import load_config

T = TypeVar("T", bound=BaseModel)
_client: anthropic.Anthropic | None = None

# If a request is declined by a safety classifier, the API reruns it on a fallback model.
FALLBACK_KW = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env / .env
    return _client


def image_blocks(paths: list[Path], limit: int = 8) -> list[dict]:
    blocks = []
    for p in paths[:limit]:
        media = mimetypes.guess_type(p.name)[0] or "image/jpeg"
        if media == "image/jpg":
            media = "image/jpeg"
        blocks.append({
            "type": "image",
            "source": {"type": "base64", "media_type": media,
                       "data": base64.standard_b64encode(p.read_bytes()).decode()},
        })
    return blocks


def structured(system: str, content: list[dict] | str, schema: type[T], effort: str = "medium") -> T:
    """One call that returns a validated Pydantic object."""
    resp = client().beta.messages.parse(
        model=load_config().model,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": content}],
        output_format=schema,
        output_config={"effort": effort},
        **FALLBACK_KW,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"Model returned no usable output (stop_reason={resp.stop_reason})")
    return resp.parsed_output


def run_agent(system: str, prompt: str | list[dict], tools: list, effort: str = "medium",
              max_iterations: int = 20):
    """Agent loop: Claude decides which tools to call until it's done. Returns the final message."""
    runner = client().beta.messages.tool_runner(
        model=load_config().model,
        max_tokens=16000,
        system=system,
        tools=tools,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": effort},
        max_iterations=max_iterations,
        **FALLBACK_KW,
    )
    return runner.until_done()
