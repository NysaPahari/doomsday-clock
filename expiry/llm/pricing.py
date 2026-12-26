"""Configurable LLM price table loader (`prices.yaml`) and cost estimator."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

DEFAULT_PRICES_PATH = Path("prices.yaml")


class ModelPrice(BaseModel):
    """Per-1M-token pricing entry for a single model (None = unconfigured placeholder)."""

    input_per_1m_usd: float | None = None
    output_per_1m_usd: float | None = None
    verified: bool = False
    note: str = "Placeholder — verify before use"


class PriceTable(BaseModel):
    """Configurable price table loaded from `prices.yaml`."""

    currency: str = "USD"
    notice: str = "PLACEHOLDER — verify before use."
    models: dict[str, ModelPrice] = Field(default_factory=dict)


def get_prices_path(explicit: str | Path | None = None) -> Path:
    """Resolve `prices.yaml` path from explicit argument or `EXPIRY_PRICES_PATH`."""
    if explicit is not None:
        return Path(explicit)
    env_path = os.environ.get("EXPIRY_PRICES_PATH")
    return Path(env_path) if env_path else DEFAULT_PRICES_PATH


def load_price_table(path: str | Path | None = None) -> PriceTable:
    """Load `prices.yaml` if present; return an empty `PriceTable` if missing."""
    resolved = get_prices_path(path)
    if not resolved.is_file():
        return PriceTable()
    raw = yaml.safe_load(resolved.read_text(encoding="utf-8")) or {}
    return PriceTable.model_validate(raw)


def estimate_cost_usd(
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
    *,
    price_table: PriceTable | None = None,
) -> float | None:
    """Estimate USD cost for a call or aggregate using `price_table`.

    Returns `None` if the model is not listed, if either price is a placeholder (`None`),
    or if token counts are unavailable.
    """
    table = price_table if price_table is not None else load_price_table()
    entry = table.models.get(model)
    if entry is None:
        return None
    if entry.input_per_1m_usd is None or entry.output_per_1m_usd is None:
        return None
    if input_tokens is None and output_tokens is None:
        return None
    in_tok = input_tokens or 0
    out_tok = output_tokens or 0
    cost = (in_tok / 1_000_000.0) * entry.input_per_1m_usd + (
        out_tok / 1_000_000.0
    ) * entry.output_per_1m_usd
    return round(cost, 6)
