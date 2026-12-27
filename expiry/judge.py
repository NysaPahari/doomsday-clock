"""One-command offline judge verification (`python -m expiry judge` / `make judge`)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from expiry.bench import run_benchmark
from expiry.demo import DEMO_CACHE_DIR
from expiry.server import create_app
from expiry.tasks import DEFAULT_TASKS_DIR, load_tasks_dir

DEFAULT_JUDGE_MODEL = "gemini-3.5-flash-lite"
QUICK_REPRESENTATIVE_TASKS: tuple[str, ...] = (
    "add_months",
    "duration_between_local_times",
    "indian_fiscal_year",
    "next_weekday",
    "unix_timestamp_2038",
)


def _step_offline_reproduce(
    *,
    model: str = DEFAULT_JUDGE_MODEL,
    cache_dir: str | Path | None = None,
    tasks_dir: str | Path = DEFAULT_TASKS_DIR,
    quick: bool = False,
) -> tuple[bool, str]:
    try:
        tasks = load_tasks_dir(tasks_dir)
        if quick:
            wanted = set(QUICK_REPRESENTATIVE_TASKS)
            tasks = [t for t in tasks if t.id in wanted]
        with tempfile.TemporaryDirectory(prefix="expiry-judge-repro-") as tmp:
            out_dir, summary = run_benchmark(
                models=[model],
                samples=1,
                tasks=tasks,
                mode="replay",
                out_dir=Path(tmp) / "run",
                cache_dir=cache_dir,
                repair=True,
                jobs=2 if quick else 1,
            )
            ms = summary.models.get(model)
            if ms is None or not (out_dir / "summary.md").is_file():
                return False, f"Missing summary for model {model!r}"
            return (
                True,
                f"{model}: {ms.failed_runs}/{ms.completed_runs} failed across {len(tasks)} tasks "
                f"(cache hits={summary.run_cost_latency.cache_hits})",
            )
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _step_validity_tests(*, quick: bool = False) -> tuple[bool, str]:
    try:
        cmd = [sys.executable, "-m", "pytest", "tests/test_tasks_validity.py", "-q"]
        if quick:
            cmd.extend(["-k", " or ".join(QUICK_REPRESENTATIVE_TASKS)])
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
        )
        last_line = next(
            (line.strip() for line in reversed(proc.stdout.splitlines()) if line.strip()),
            f"exit={proc.returncode}",
        )
        return proc.returncode == 0, last_line
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _step_demo_server_check() -> tuple[bool, str]:
    try:
        if not DEMO_CACHE_DIR.is_dir():
            return False, f"Demo cache directory not found: {DEMO_CACHE_DIR}"
        with tempfile.TemporaryDirectory(prefix="expiry-judge-demo-") as tmp:
            tmp_path = Path(tmp)
            app = create_app(
                results_dir=tmp_path / "runs",
                reports_dir=tmp_path / "reports",
                cache_dir=DEMO_CACHE_DIR,
                audit_log_path=tmp_path / "audit.jsonl",
                feedback_log_path=tmp_path / "feedback.jsonl",
                llm_mode="replay",
            )
            client = TestClient(app)
            for route in ("/", "/results", "/api/health", "/api/demo", "/static/strings.json"):
                resp = client.get(route)
                if resp.status_code != 200:
                    return False, f"GET {route} returned HTTP {resp.status_code}"
            health = client.get("/api/health").json()
            if health.get("response_source") != "recorded":
                return False, f"Expected response_source='recorded', got {health!r}"
            return True, "Demo server healthy (HTTP 200, response_source=recorded)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def run_judge(
    *,
    model: str = DEFAULT_JUDGE_MODEL,
    cache_dir: str | Path | None = None,
    tasks_dir: str | Path = DEFAULT_TASKS_DIR,
    skip_validity: bool = False,
    quick: bool = False,
) -> list[tuple[str, bool, str]]:
    """Run all offline judge verification steps and return `(name, passed, detail)`."""
    results: list[tuple[str, bool, str]] = []
    ok_repro, msg_repro = _step_offline_reproduce(
        model=model,
        cache_dir=cache_dir,
        tasks_dir=tasks_dir,
        quick=quick,
    )
    label_suffix = " (quick: 5 tasks)" if quick else " (full: 20 tasks)"
    results.append(
        (f"Offline benchmark reproduction (LLM_MODE=replay){label_suffix}", ok_repro, msg_repro)
    )

    if skip_validity:
        results.append(("Reference-vs-naive validity tests", True, "skipped"))
    else:
        ok_val, msg_val = _step_validity_tests(quick=quick)
        results.append((f"Reference-vs-naive validity tests{label_suffix}", ok_val, msg_val))

    ok_demo, msg_demo = _step_demo_server_check()
    results.append(("Offline demo server startup & health check", ok_demo, msg_demo))
    return results


def judge_main(args: Any) -> int:
    """CLI handler for `python -m expiry judge`."""
    results = run_judge(
        model=getattr(args, "model", DEFAULT_JUDGE_MODEL),
        cache_dir=getattr(args, "cache_dir", None),
        tasks_dir=getattr(args, "tasks_dir", DEFAULT_TASKS_DIR),
        quick=bool(getattr(args, "quick", False)),
    )
    passed_count = 0
    for idx, (name, ok, detail) in enumerate(results, start=1):
        status = "PASS" if ok else "FAIL"
        if ok:
            passed_count += 1
        print(f"[{status}] {idx}. {name} — {detail}")

    overall = "PASS" if passed_count == len(results) else "FAIL"
    print(f"Overall: {overall} ({passed_count}/{len(results)})")
    return 0 if passed_count == len(results) else 1
