"""Unit tests for Oracle D metamorphic time-zone check."""

from __future__ import annotations

from expiry.oracles import METAMORPHIC_TIMEZONES, check_oracle_d
from expiry.sandbox.models import SandboxRequest, SandboxResult
from expiry.tasks.schema import TaskCase


class _StubRunner:
    def __init__(self, values_by_tz: dict[str, str]) -> None:
        self.values_by_tz = values_by_tz
        self.seen_timezones: list[str] = []

    def run(self, request: SandboxRequest) -> SandboxResult:
        self.seen_timezones.append(request.tz)
        return SandboxResult(
            ok=True,
            status="ok",
            return_value=self.values_by_tz[request.tz],
            return_type="str",
            frozen_time=request.frozen_time,
            tz=request.tz,
        )


def test_oracle_d_detects_drift_across_four_timezones() -> None:
    case = TaskCase(
        name="utc_midnight_boundary",
        frozen_time="2028-02-29T23:30:00+00:00",
        tz="UTC",
    )

    drifting_runner = _StubRunner(
        {
            "UTC": "2028-02-29",
            "Asia/Kolkata": "2028-03-01",
            "America/Los_Angeles": "2028-02-29",
            "Pacific/Kiritimati": "2028-03-01",
        }
    )
    bad = check_oracle_d("def f(): pass", "f", case, drifting_runner)  # type: ignore[arg-type]
    assert bad.passed is False
    assert "varies across time zones" in bad.message
    assert tuple(drifting_runner.seen_timezones) == METAMORPHIC_TIMEZONES

    invariant_runner = _StubRunner({tz: "2028-02-29" for tz in METAMORPHIC_TIMEZONES})
    good = check_oracle_d("def f(): pass", "f", case, invariant_runner)  # type: ignore[arg-type]
    assert good.passed is True
