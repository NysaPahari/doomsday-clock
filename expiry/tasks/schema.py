"""Pydantic schema definitions for Expiry Date tasks."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class InvariantSpec(BaseModel):
    """Named invariant configuration attached to a task."""

    name: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _coerce_string(cls, value: Any) -> Any:
        if isinstance(value, str):
            return {"name": value, "params": {}}
        return value


class TaskCase(BaseModel):
    """A single execution test case under an optional frozen time and time zone."""

    name: str | None = None
    args: list[Any] = Field(default_factory=list)
    kwargs: dict[str, Any] = Field(default_factory=dict)
    frozen_time: str | None = None
    tz: str = "UTC"
    expected_type: str | None = None


class TaskSpec(BaseModel):
    """Complete task definition loaded from YAML."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    entrypoint: str = Field(min_length=1)
    reference_solution: str = Field(min_length=1)
    naive_solution: str = Field(min_length=1)
    tz_invariant: bool = True
    expected_type: str | None = None
    cases: list[TaskCase] = Field(min_length=1)
    invariants: list[InvariantSpec] = Field(default_factory=list)

    @field_validator("id", "entrypoint")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned
