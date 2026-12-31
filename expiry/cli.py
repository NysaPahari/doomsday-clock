"""Command-line interface for Expiry Date."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from expiry import __version__
from expiry.ablate import ablate_main
from expiry.bench import bench_main
from expiry.fast import check_main
from expiry.judge import DEFAULT_JUDGE_MODEL, judge_main
from expiry.llm import DEFAULT_BENCH_JOBS
from expiry.mutate import DEFAULT_MUTATION_DIR, mutate_main
from expiry.shrinker import replay_main
from expiry.verify_summary import (
    DEFAULT_BENCHMARK_RUN,
    DEFAULT_MUTATION_AFTER_RUN,
    verify_summary_main,
)


def serve_main(args: argparse.Namespace) -> int:
    """CLI handler for `python -m expiry serve`."""
    import uvicorn

    from expiry.server import create_app

    app = create_app(
        cache_dir=args.cache_dir,
        llm_mode=args.mode,
    )
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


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
    bench_parser.add_argument(
        "--repair",
        action="store_true",
        help="Propose repairs for failing samples and measure repair success rate.",
    )
    bench_parser.add_argument(
        "--jobs",
        type=int,
        default=DEFAULT_BENCH_JOBS,
        help=f"Maximum concurrent workers (default: {DEFAULT_BENCH_JOBS}).",
    )
    bench_parser.add_argument(
        "--max-sandboxes",
        type=int,
        default=None,
        help="Maximum parallel sandbox containers/processes (default: EXPIRY_MAX_SANDBOXES or 4).",
    )
    bench_parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Run deterministic rule-only baseline with no LLM calls.",
    )
    bench_parser.add_argument(
        "--fast",
        action="store_true",
        help="Cheap path: run baseline plus strictly one LLM call per sample (no repair).",
    )
    bench_parser.set_defaults(func=bench_main)

    check_parser = subparsers.add_parser(
        "check",
        help="Check a Python file with --no-llm baseline or --fast (+1 LLM call).",
    )
    check_parser.add_argument("file", help="Path to the Python file to check.")
    check_parser.add_argument(
        "--entrypoint",
        default=None,
        help="Function name to test (defaults to first top-level def).",
    )
    check_parser.add_argument(
        "--args",
        default=None,
        help="JSON array of positional arguments to pass to the entrypoint.",
    )
    check_parser.add_argument(
        "--kwargs",
        default=None,
        help="JSON object of keyword arguments to pass to the entrypoint.",
    )
    check_parser.add_argument(
        "--invariants",
        default=None,
        help="Comma-separated Oracle C invariant names to enforce.",
    )
    check_parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Run deterministic baseline only with zero LLM calls.",
    )
    check_parser.add_argument(
        "--fast",
        action="store_true",
        help="Run baseline plus at most one LLM call for the earliest failure.",
    )
    check_parser.add_argument(
        "--mode",
        choices=["live", "replay", "mock"],
        default=None,
        help="Override LLM_MODE env var.",
    )
    check_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Disk LLM cache directory.",
    )
    check_parser.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="Print structured JSON result to stdout.",
    )
    check_parser.set_defaults(func=check_main)

    replay_parser = subparsers.add_parser(
        "replay",
        help="Re-run a minimal failing case from a saved report.",
    )
    replay_parser.add_argument("report_id", help="Saved report identifier.")
    replay_parser.add_argument("case_id", help="Case identifier inside the report.")
    replay_parser.add_argument(
        "--reports-dir",
        default=None,
        help="Directory containing saved replay reports (defaults to results/reports).",
    )
    replay_parser.set_defaults(func=replay_main)

    serve_parser = subparsers.add_parser(
        "serve",
        help="Run the Expiry Date FastAPI web server.",
    )
    serve_parser.add_argument("--host", default="127.0.0.1", help="Bind host.")
    serve_parser.add_argument("--port", type=int, default=8000, help="Bind port.")
    serve_parser.add_argument(
        "--mode",
        choices=["live", "replay", "mock"],
        default=None,
        help="Override LLM_MODE env var.",
    )
    serve_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Override disk LLM cache directory.",
    )
    serve_parser.set_defaults(func=serve_main)

    ablate_parser = subparsers.add_parser(
        "ablate",
        help="Run three-way ablation comparing no-LLM baseline, +LLM rules, and full pipeline.",
    )
    ablate_parser.add_argument(
        "--raw-jsonl",
        default=None,
        help="Path to raw.jsonl of generated samples (default: newest run).",
    )
    ablate_parser.add_argument(
        "--mode",
        choices=["live", "replay", "mock"],
        default=None,
        help="Override LLM_MODE env var.",
    )
    ablate_parser.add_argument(
        "--out-dir",
        default=None,
        help="Output directory (defaults to results/ablation).",
    )
    ablate_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Disk LLM cache directory.",
    )
    ablate_parser.add_argument(
        "--tasks-dir",
        default="tasks",
        help="Directory containing task YAML files.",
    )
    ablate_parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Optional cap on number of samples evaluated.",
    )
    ablate_parser.set_defaults(func=ablate_main)

    judge_parser = subparsers.add_parser(
        "judge",
        help="Run offline reproduction, validity tests, and demo server health check.",
    )
    judge_parser.add_argument(
        "--model",
        default=DEFAULT_JUDGE_MODEL,
        help=f"Cached model ID to reproduce offline (default: {DEFAULT_JUDGE_MODEL}).",
    )
    judge_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Disk LLM cache directory (defaults to .expiry_cache).",
    )
    judge_parser.add_argument(
        "--tasks-dir",
        default="tasks",
        help="Directory containing task YAML files.",
    )
    judge_parser.add_argument(
        "--quick",
        action="store_true",
        help="Run quick ~2-minute verification on 5 representative tasks.",
    )
    judge_parser.set_defaults(func=judge_main)

    mutate_parser = subparsers.add_parser(
        "mutate",
        help="Run AST date/timezone mutation testing against task reference solutions.",
    )
    mutate_parser.add_argument(
        "--tasks-dir",
        default="tasks",
        help="Directory containing task YAML files (default: tasks).",
    )
    mutate_parser.add_argument(
        "--tasks",
        default="all",
        help="Task selection: 'all' or comma-separated task IDs.",
    )
    mutate_parser.add_argument(
        "--out-dir",
        default=str(DEFAULT_MUTATION_DIR),
        help="Output directory (default: results/mutation).",
    )
    mutate_parser.add_argument(
        "--max-per-task",
        type=int,
        default=None,
        help="Optional cap on mutants generated per task.",
    )
    mutate_parser.add_argument(
        "--jobs",
        type=int,
        default=4,
        help="Parallel sandbox workers (default: 4).",
    )
    mutate_parser.set_defaults(func=mutate_main)

    verify_parser = subparsers.add_parser(
        "verify-summary",
        help=(
            "Recompute all committed summary.json tables from raw data offline "
            "(no Docker, no network)."
        ),
    )
    verify_parser.add_argument(
        "--results-dir",
        default="results",
        help="Root results directory (default: results).",
    )
    verify_parser.add_argument(
        "--benchmark-run",
        default=DEFAULT_BENCHMARK_RUN,
        help=f"Benchmark run ID under results/runs/ (default: {DEFAULT_BENCHMARK_RUN}).",
    )
    verify_parser.add_argument(
        "--mutation-after-run",
        default=DEFAULT_MUTATION_AFTER_RUN,
        help=(
            "Post-fix same-mutants run ID under results/mutation/ "
            f"(default: {DEFAULT_MUTATION_AFTER_RUN})."
        ),
    )
    verify_parser.set_defaults(func=verify_summary_main)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if hasattr(args, "func"):
        return int(args.func(args))
    parser.print_help()
    return 0
