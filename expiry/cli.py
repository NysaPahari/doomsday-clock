"""Command-line interface for Expiry Date."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from expiry import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="expiry",
        description=(
            "Stress-test AI-written Python code under simulated dates and time zones. "
            "Verdicts come from executing code, never from an LLM judging code."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
