"""Structured result models for Expiry Date oracles."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class OracleFinding(BaseModel):
    """Outcome from a single oracle evaluation."""

    oracle: Literal["A", "B", "C", "D", "E"]
    passed: bool
    is_warning: bool = False
    case_name: str | None = None
    frozen_time: str | None = None
    tz: str | None = None
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class OracleReport(BaseModel):
    """Combined structured report across Oracles A-E."""

    task_id: str
    passed: bool
    verdict: Literal["pass", "fail", "inconclusive"] = "pass"
    findings: list[OracleFinding] = Field(default_factory=list)
    warnings: list[OracleFinding] = Field(default_factory=list)
    earliest_failure: OracleFinding | None = None
