"""Command-line interface for Expiry Date."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from expiry import __version__
from expiry.bench import bench_main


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

    subparsers = parser.add_subparsers(dest="command")
    bench_parser = subparsers.add_parser(
        "bench",
        help="Run LLM benchmark across tasks and write summary artifacts.",
    )
    bench_parser.add_argument(
        "--models",
        default="mock:default",
        help="Comma-separated model specs (e.g. anthropic,openai or mock:demo).",
    )
    bench_parser.add_argument(
        "--samples",
        type=int,
        default=1,
        help="Number of samples per model/task pair.",
    )
    bench_parser.add_argument(
        "--tasks",
        default="all",
        help="Task selection: 'all' or comma-separated task IDs.",
    )
    bench_parser.add_argument(
        "--tasks-dir",
        default="tasks",
        help="Directory containing task YAML files.",
    )
    bench_parser.add_argument(
        "--mode",
        choices=["live", "replay", "mock"],
        default=None,
        help="Override LLM_MODE env var (live | replay | mock).",
    )
    bench_parser.add_argument(
        "--out-dir",
        default=None,
        help="Output directory (defaults to results/runs/<timestamp>).",
    )
    bench_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Disk LLM cache directory (defaults to .expiry_cache).",
    )
    bench_parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run a cheap 2 tasks x 1 sample smoke check.",
    )
    bench_parser.set_defaults(func=bench_main)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if hasattr(args, "func"):
        return int(args.func(args))
    parser.print_help()
    return 0
