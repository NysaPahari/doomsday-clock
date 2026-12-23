"""Oracles A-E for Expiry Date."""

from expiry.oracles.crash_diff import check_oracle_a, check_oracle_b
from expiry.oracles.invariants import INVARIANT_REGISTRY, check_oracle_c
from expiry.oracles.models import OracleFinding, OracleReport
from expiry.oracles.runner import run_oracles
from expiry.oracles.static_check import check_oracle_e
from expiry.oracles.timezone import METAMORPHIC_TIMEZONES, check_oracle_d

__all__ = [
    "INVARIANT_REGISTRY",
    "METAMORPHIC_TIMEZONES",
    "OracleFinding",
    "OracleReport",
    "check_oracle_a",
    "check_oracle_b",
    "check_oracle_c",
    "check_oracle_d",
    "check_oracle_e",
    "run_oracles",
]
