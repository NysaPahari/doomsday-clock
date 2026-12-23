"""Oracle E: static AST warnings for stale date/time assumptions."""

from __future__ import annotations

import ast
import re

from expiry.oracles.models import OracleFinding

_ISO_DATE_PREFIX_RE = re.compile(r"^(?:19\d{2}|20\d{2})-\d{2}-\d{2}")


def _attr_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def check_oracle_e(code: str) -> list[OracleFinding]:
    """Oracle E: inspect AST for stale date/time assumptions.

    Warnings are never failures (`is_warning=True`, `passed=True`).
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    warnings: list[OracleFinding] = []
    has_naive_now = False
    has_aware_construct = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, int) and not isinstance(node.value, bool):
                if 2020 <= node.value <= 2099:
                    warnings.append(
                        OracleFinding(
                            oracle="E",
                            passed=True,
                            is_warning=True,
                            message=f"Hardcoded year literal {node.value} at line {node.lineno}",
                            details={
                                "kind": "hardcoded_year",
                                "year": node.value,
                                "line": node.lineno,
                            },
                        )
                    )
            elif isinstance(node.value, str) and _ISO_DATE_PREFIX_RE.match(node.value):
                warnings.append(
                    OracleFinding(
                        oracle="E",
                        passed=True,
                        is_warning=True,
                        message=(f"Hardcoded date string {node.value!r} at line {node.lineno}"),
                        details={
                            "kind": "hardcoded_date_literal",
                            "value": node.value,
                            "line": node.lineno,
                        },
                    )
                )

        if isinstance(node, ast.Attribute):
            if node.attr in {"utcnow", "utcfromtimestamp"}:
                warnings.append(
                    OracleFinding(
                        oracle="E",
                        passed=True,
                        is_warning=True,
                        message=(
                            f"Deprecated naive UTC API `{node.attr}` used at line {node.lineno}"
                        ),
                        details={"kind": "utcnow", "attr": node.attr, "line": node.lineno},
                    )
                )
            if node.attr in {"timezone", "ZoneInfo", "astimezone", "tzinfo"}:
                has_aware_construct = True

        if isinstance(node, ast.Name) and node.id in {"timezone", "ZoneInfo"}:
            has_aware_construct = True

        if isinstance(node, ast.Call):
            fn_name = _attr_name(node.func)
            if fn_name in {"now", "today"} and not node.args and not node.keywords:
                has_naive_now = True
            if fn_name == "timedelta":
                for kw in node.keywords:
                    if kw.arg == "days" and isinstance(kw.value, ast.Constant):
                        if kw.value.value in {30, 365}:
                            warnings.append(
                                OracleFinding(
                                    oracle="E",
                                    passed=True,
                                    is_warning=True,
                                    message=(
                                        f"Approximate `timedelta(days={kw.value.value})` "
                                        f"at line {node.lineno}"
                                    ),
                                    details={
                                        "kind": "approx_timedelta",
                                        "days": kw.value.value,
                                        "line": node.lineno,
                                    },
                                )
                            )

    if has_naive_now and has_aware_construct:
        warnings.append(
            OracleFinding(
                oracle="E",
                passed=True,
                is_warning=True,
                message="Potential mixing of naive `now()`/`today()` with timezone-aware APIs",
                details={"kind": "naive_aware_mixing"},
            )
        )

    return warnings
