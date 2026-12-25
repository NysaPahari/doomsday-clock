# Architecture

Expiry Date (`doomsday-clock`) separates **proposal and explanation** (LLM-assisted, cached on disk, secret-scrubbed) from **verdicts** (strictly derived from executing Python code inside a hardened Docker sandbox with `time-machine`).

## System Flow

```mermaid
flowchart TD
    User["User (CLI or Vanilla Web UI)"] -->|"Paste code / Run bench"| Scrubber["Secret Scrubber (expiry/safety/scrubber.py)"]
    Scrubber -->|"Redacted prompt"| LLM["LLM Interface (Anthropic / OpenAI-compatible / Mock)"]
    LLM <-->|"SHA-256 cache key"| Cache["Disk Cache (.expiry_cache / demo_cache)"]
    LLM -->|"Editable proposal"| Gate["Human Approval Gate (Rules & Fixes)"]
    Gate -->|"Approved"| Runner["Runner & Daily Scan (2027-01-01 to 2040-12-31)"]
    Runner -->|"JSON over stdin/stdout"| Sandbox["Docker Sandbox (non-root, --network none, --read-only, 20s timeout)"]
    Sandbox -->|"Frozen time + TZ (time-machine)"| Oracles["Oracles A-E (Crash, Diff, Invariants, TZ Metamorphic, AST Warnings)"]
    Oracles -->|"Failing cases only"| Fixer["Fixer (No Reference Leakage + Held-Out Retest)"]
    Fixer -->|"Diff + Before/After"| Gate
    Oracles -->|"Minimal failing input"| Shrinker["Shrinker & Replay Reports (results/reports/)"]
    Oracles -->|"Raw records"| Bench["Bench Aggregator (Wilson 95% CI -> results/runs/)"]
    Gate -->|"Append-only JSONL"| Audit["Audit Log (results/audit.jsonl)"]
    Runner -->|"Append-only JSONL"| Audit
```

## Module Layout

| Path | Responsibility |
| --- | --- |
| `expiry/sandbox/` | Hardened Docker runner (`runner.py`), Pydantic request/result models (`models.py`), and standalone container harness (`harness.py`) using `time-machine` and `zoneinfo`. |
| `expiry/tasks/` | Pydantic task schema (`schema.py`) and YAML loader (`loader.py`) for the 20 self-authored tasks in `tasks/`. |
| `expiry/oracles/` | Oracles A–E: crash/timeout/type (`crash_diff.py`), differential vs reference (`crash_diff.py`), named invariants (`invariants.py`), metamorphic time-zone invariance (`timezone.py`), AST static warnings (`static_check.py`), and combined runner (`runner.py`). |
| `expiry/llm/` | Unified `LLMProvider` interface (`base.py`), Anthropic and OpenAI-compatible HTTP providers (`providers.py`), content-addressed disk cache (`cache.py`), and `LLM_MODE` (`live \| replay \| mock`). |
| `expiry/safety/` | Regex secret scrubber (`scrubber.py`) and append-only JSONL audit logger (`audit.py`). |
| `expiry/analyzer.py` | Proposes editable invariants and risky dates without executing code; enforces `require_approved`. |
| `expiry/runner.py` | Generate-and-evaluate pipeline plus single-process daily scan (`2027-01-01`..`2040-12-31`). |
| `expiry/shrinker.py` | Shrinks failing inputs and persists replayable reports for `python -m expiry replay <report_id> <case_id>`. |
| `expiry/explainer.py` | Generates a one-sentence plain-language impact summary for verified failures. |
| `expiry/fixer.py` | Proposes repairs from failing code + failing cases only (never the reference solution), retests on original + held-out dates, and enforces approval before applying. |
| `expiry/bench.py` | Aggregates per-model failure rates, Oracle A–D breakdowns, median earliest failing date, and repair success rates with Wilson 95% confidence intervals. |
| `expiry/server/` & `expiry/web/` | FastAPI server and zero-build vanilla HTML/CSS/JS frontend with offline `demo_cache/` support. |

## Execution Isolation

Every untrusted execution uses a stdin/stdout JSON protocol with no host bind-mounts. The container runs as UID/GID `10001:10001` with `--network none`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, `--memory 256m`, `--cpus 0.5`, `--pids-limit 64`, `--cap-drop ALL`, `--security-opt no-new-privileges`, and a 20s timeout enforced with `docker rm -f`. If Docker is unavailable, execution is refused unless `ALLOW_UNSAFE_SUBPROCESS=1` is explicitly set.
