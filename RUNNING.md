# Running Expiry Date (`doomsday-clock`)

This guide lets anyone run Expiry Date on **Windows, macOS, or Linux**—completely offline with no API key, or live against your own Python code with your own API key.

> ### Quick Start (Verified Offline Commands — No API Key Required)
> ```bash
> # 1. Instant summary verification (<1s, no Docker, no network)
> #    Recomputes every summary.json table (benchmark, mutation before/after, holdout, ablation, repair) from committed raw data.
> python -m expiry verify-summary   # or: make verify-summary
>
> # 2. Offline web demo (~2s startup, no key) — opens Recorded demo UI at http://127.0.0.1:8000
> python -m expiry serve --mode replay --cache-dir demo_cache --host 127.0.0.1 --port 8000
> #    Verify endpoints while running (<1s):
> curl -sI http://127.0.0.1:8000/ && curl -sI http://127.0.0.1:8000/results
>
> # 3. Quick judge check (full re-execution of 5 tasks + 5 validity tests + demo health; ~7-10 min on Windows Docker Desktop)
> #    Proves what verify-summary cannot: the Docker sandbox and Oracles A-E actually executed and reproduced the verdicts.
> python -m expiry judge --quick    # or: make judge-quick
>
> # 4. Full offline reproduction of the newest 20/20 benchmark run (full re-execution, ~10-15 min on Windows Docker Desktop; 40/40 cache hits)
> #    Proves what verify-summary cannot: all 40 cached generations actually ran through the Docker oracles to produce the 20/20 table.
> LLM_MODE=replay python -m expiry bench --models gemini-helium,gemini-3.5-flash-lite --samples 1 --tasks all --repair --jobs 2 --mode replay
>
> # 5. Lint + full test suite (full re-execution of 145+ tests including all 20 Docker validity tests; ~31-38 min on Windows Docker Desktop)
> #    Proves what verify-summary cannot: every unit, security, robustness, accessibility, and Docker oracle validity test passes.
> python -m ruff check . && python -m ruff format --check . && python -m pytest -q
> ```
> **Verified on 2026-12-30** — OS: Windows 11 (PowerShell 5.1); Docker: Docker Desktop `29.10.2` running (`doomsday-clock-sandbox` built); Commands & measured timings: `python -m expiry verify-summary` (PASS 6/6, no Docker) `<1s`, demo server `/` & `/results` curl check (HTTP 200) `0.84s`, `python -m expiry judge --quick` (PASS 3/3) `440.5s`–`605.3s` (~7–10 min), offline 20/20 benchmark reproduction (`40/40` cached) `830.7s` (~13m 51s), `make check` (`ruff` + `pytest`) `1860.5s`–`2258.1s` (~31–38 min); Linux timings: *unmeasured*.

---

## 1. Prerequisites

| Tool | Required Version / Notes |
| --- | --- |
| **Python** | `3.11+` (`python --version` or `python3 --version`) |
| **Docker** | Docker Desktop (Windows/macOS) or Docker Engine (Linux) — **must be running** before executing untrusted code |
| **Git** | Any recent version (`git --version`) |
| **Windows timezone data** | `pip install tzdata` (required on Windows for Python's `zoneinfo.ZoneInfo`) |
| **`make`** *(optional)* | Pre-installed on macOS/Linux; optional on Windows (`mingw32-make` or use the plain `python -m expiry ...` commands below) |

---

## 2. Setup

### Clone and install

**macOS / Linux:**
```bash
git clone https://github.com/NysaPahari/doomsday-clock.git
cd doomsday-clock
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
docker build -f Dockerfile.sandbox -t doomsday-clock-sandbox .
```

**Windows (PowerShell):**
```powershell
git clone https://github.com/NysaPahari/doomsday-clock.git
cd doomsday-clock
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]" tzdata
docker build -f Dockerfile.sandbox -t doomsday-clock-sandbox .
```

> **Windows tip (new terminal tabs):** Opening a new PowerShell tab does **not** keep `.venv` activated. Either run `.\.venv\Scripts\Activate.ps1` in each new tab, or prefix every command with `.\.venv\Scripts\python.exe -m expiry ...` (otherwise global Python fails with `ModuleNotFoundError: No module named 'yaml'`).

### Make targets and plain Python equivalents

| Purpose | `make` form | Plain Python equivalent (no `make` needed) |
| --- | --- | --- |
| Create venv & install | `make setup` | `python -m venv .venv` then `pip install -e ".[dev]"` |
| Build sandbox image | `make sandbox-build` | `docker build -f Dockerfile.sandbox -t doomsday-clock-sandbox .` |
| Instant summary verification (<1s, no Docker, no network) | `make verify-summary` | `python -m expiry verify-summary` |
| Lint + tests | `make check` | `python -m ruff check .` and `python -m pytest` |
| Offline benchmark reproduction | `make reproduce` | `python -m expiry bench --models gemini-3.5-flash-lite --samples 1 --tasks all --mode replay --repair --jobs 1` |
| Offline web demo | `make demo` | `python -m expiry serve --mode replay --cache-dir demo_cache` |
| One-command judge check (quick: 5 tasks, ~8 min measured on Windows Docker; ~1–2 min Linux unmeasured estimate) | `make judge-quick` | `python -m expiry judge --quick` |
| One-command judge check (full: 20 tasks, ~11–20 min on Windows Docker; ~5–8 min Linux unmeasured estimate) | `make judge` | `python -m expiry judge` |
| Three-way ablation | `make ablate` | `python -m expiry ablate --mode replay` |
| AST mutation testing | `make mutate` | `python -m expiry mutate` |

---

## 3. Three Ways to Run

### Option A: Offline Benchmark Reproduction (`LLM_MODE=replay`) — No Key, No Network

Replays the committed benchmark cache (`.expiry_cache/`) through the sandbox and regenerates `results/runs/<timestamp>/summary.md`. Never touches the network.

**Command (`make`):**
```bash
LLM_MODE=replay make reproduce
```
**Command (Windows PowerShell / no `make`):**
```powershell
$env:LLM_MODE="replay"
python -m expiry bench --models gemini-3.5-flash-lite --samples 1 --tasks all --mode replay --repair --jobs 1
```
**One-command judge verification:**
```bash
# Quick check (5 representative tasks + validity + demo health; ~8 min measured on Windows Docker, ~1–2 min Linux unmeasured estimate)
python -m expiry judge --quick   # or: make judge-quick

# Full check (all 20 tasks + all 20 validity tests + demo health; ~11–20 min on Windows Docker, ~5–8 min Linux unmeasured estimate)
python -m expiry judge           # or: make judge
```
- **Expected output:** `20/20` tasks evaluated for `gemini-3.5-flash-lite` (`1/20` failed, `5.0%`, 95% Wilson CI `0.9%–23.6%`, earliest failing date `2028-03-12T08:00:00+00:00`), matching the committed `results/runs/20261226T120913Z/summary.md`.
- **Approximate time:** ~3–8 minutes inside Docker with `--jobs 1` (faster with `--jobs 2` or `--jobs 4`; sandbox execution only, zero API wait).

---

### Option B: Offline Web Demo (`make demo`) — No Key, No Network

Starts the local FastAPI web app replaying pre-recorded responses from `demo_cache/`, displaying the **"Recorded demo"** badge in the header.

**Command (`make`):**
```bash
make demo
```
**Command (no `make`):**
```bash
python -m expiry serve --mode replay --cache-dir demo_cache
```
- **Expected output:** Uvicorn starts on `http://127.0.0.1:8000`. Open `http://127.0.0.1:8000` in your browser, click **Load Buggy Demo (add_months)** → **Analyze Code** → **Approve Rules** → **Run 2027–2040 Scan** → **Suggest Fix** → **Approve & Apply Fix**. A collapsible **Next step** popup in the bottom-right corner tracks your current step and points to the next button to click.
- **Editing Oracle C checkboxes or risky dates:** Ticking additional invariants (such as `tz_aware_iso_datetime` or `in_range`) works offline in demo mode — the sandbox runs every approved rule, skips parameterless `in_range` safely, and falls back to a deterministic grounded template explanation for any failure message not pre-recorded in `demo_cache/`. Note that ticking rules that do not apply to a plain `YYYY-MM-DD` date string adds extra failure cards (one per risky date × failing rule, plus the daily scan card).
- **Replaying a failure (`Copy Replay`):** Clicking **Copy Replay** copies `python -m expiry replay <report_id> <case_id>` to your clipboard. Open a **second terminal tab** (so the web server keeps running), activate `.venv` (or prefix with `.\.venv\Scripts\python.exe`), and paste the command to independently reproduce that failure from `results/reports/<report_id>.json`.
- **Applying & re-verifying the fix:** Clicking **Approve & Apply Fix** replaces the editor with the fixed `add_months` code, which is also pre-recorded in `demo_cache/`, so you can click **Analyze Code** → **Approve Rules** → **Run 2027–2040 Scan** again offline to verify zero failures (only a non-failing Oracle E static warning remains for the hardcoded default argument `'2028-01-31'`).
- **Note on custom code in offline demo mode:** Strict `replay` mode only serves the pre-recorded buggy and fixed `add_months` demo snippets in `demo_cache/`. Clicking **Analyze Code** on any other custom Python code intentionally returns HTTP 400 `"not in cache; run with LLM_MODE=live and your own key"` — click **Load Buggy Demo (add_months)** to replay the demo, or switch to Option C (`--mode live` or `--no-llm`).
- **Approximate time:** Starts in ~2 seconds; full demo walkthrough takes ~15–30 seconds.

---

### Option C: Live Run on Your Own Code with Your Own API Key

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Get a Gemini API key from [aistudio.google.com](https://aistudio.google.com).
3. Edit `.env` (never commit it) and set:
   ```env
   LLM_MODE=live
   OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
   OPENAI_API_KEY=your-gemini-api-key-here
   EXPIRY_BENCH_MODELS=<model-id-copied-from-google-ai-studio>
   EXPIRY_HELPER_MODEL=<model-id-copied-from-google-ai-studio>
   ```
   Copy the exact model ID from Google AI Studio's model list.
4. Check a single Python file (CLI) or start the live web UI:
   > **Never enter API keys in the browser UI.** Expiry Date reads keys only from `.env` at the repo root (gitignored and never committed).
   ```bash
   # Live web UI ("Live" badge; uses EXPIRY_HELPER_MODEL and your key from .env)
   python -m expiry serve --mode live --host 127.0.0.1 --port 8000
   # Windows PowerShell without activating .venv:
   .\.venv\Scripts\python.exe -m expiry serve --mode live --host 127.0.0.1 --port 8000

   # CLI cheap path: deterministic baseline + at most 1 LLM call
   python -m expiry check path/to/your_file.py --fast --mode live
   # Windows PowerShell without activating .venv:
   .\.venv\Scripts\python.exe -m expiry check path\to\your_file.py --fast --mode live

   # CLI zero-LLM deterministic baseline (no key needed)
   python -m expiry check path/to/your_file.py --no-llm
   ```
- **Quota & cost note:** Free-tier Gemini keys have low daily rate/request limits and may not include every model. A full 20-task live benchmark may not be feasible on the free tier, whereas checking a single code sample needs only a handful of calls (1–3 calls, or 0 calls with `--no-llm`).
- **Expected output:** Structured verdict (*Failure proven*, *Warning*, *No failure found*, or *Inconclusive*), earliest failing date, and optional grounded explanation / verified fix.
- **Approximate time:** ~5–20 seconds per file depending on API latency.

---

## 4. Supported and Tested Models

The complete committed benchmark run on **2026-12-28** (`results/runs/20261228T144244Z`, 20 tasks × 1 sample, 0 generation errors) tested these exact model IDs:

| Model ID | Provider Endpoint | Benchmark Date | Status in Committed Cache |
| --- | --- | --- | --- |
| `gemini-helium` | `https://generativelanguage.googleapis.com/v1beta/openai/` | 2026-12-28 | 20/20 tasks cached (`0/20` failed, 95% CI `0.0%–16.1%`; reproducible offline) |
| `gemini-3.5-flash-lite` | `https://generativelanguage.googleapis.com/v1beta/openai/` | 2026-12-28 | 20/20 tasks + repair cached (`1/20` failed, 95% CI `0.9%–23.6%`; reproducible offline) |

Any Anthropic model (`ANTHROPIC_API_KEY` + `ANTHROPIC_MODEL`) or OpenAI-compatible model (`OPENAI_BASE_URL` + `OPENAI_API_KEY`) is also supported through the unified provider interface.

### Independent Holdout Mutation Result

An independent 16-mutant holdout manifest was frozen in commit `dd2bdcd` (`mutants_holdout/MANIFEST.md`) before running in Docker (`TZ=UTC`). In `results/mutation_holdout/summary.md`, **`15/16` mutants were killed (`93.8%`, 95% Wilson CI `71.7%–98.9%`)**. One survivor (`H05`, `indian_fiscal_year` starting in March) exposed a missing mid-March case, fixed afterwards in commit `0ffdbfe`, recorded as post-hoc in `results/mutation_holdout/posthoc_H05.md`, and **not** part of the independent score. These mutants were written by the same AI tool that built the oracles, so a human-written set would be a stronger test.

---

## 5. Troubleshooting

| Symptom / Error | Plain Meaning | Fix |
| --- | --- | --- |
| `SandboxUnavailableError: Docker is unavailable` | Docker Desktop / Docker Engine is stopped or not installed. | Start Docker Desktop and wait until `docker info` succeeds. For local dev on trusted code only, you may set `ALLOW_UNSAFE_SUBPROCESS=1`. |
| `Sandbox image 'doomsday-clock-sandbox' not found` | Sandbox image has not been built yet. | Run `docker build -f Dockerfile.sandbox -t doomsday-clock-sandbox .` |
| `HTTP 401 Unauthorized` | API key is missing, expired, or invalid. | Check `OPENAI_API_KEY` (or `ANTHROPIC_API_KEY`) in `.env`. |
| `HTTP 403 Forbidden` | Your key does not have permission or billing enabled for this model/region. | Pick a model enabled for your account in Google AI Studio. |
| `HTTP 404 Not Found` | The model ID or base URL does not exist. | Verify `OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/` and copy the exact model ID from Google AI Studio. |
| `HTTP 429 Too Many Requests` | Rate limit or daily free-tier quota exceeded. | Expiry Date retries automatically with backoff; keep `--jobs 1` or `--jobs 2`, or switch to `--no-llm` / `--mode replay`. |
| `not in cache; run with LLM_MODE=live and your own key` | Strict `replay` mode refused to call the network for an uncached prompt/model. | Use a cached model (`gemini-3.5-flash-lite` for `reproduce`, or `demo_cache` for `demo`), or switch to `LLM_MODE=live` with your own key. |
| `ZoneInfoNotFoundError` on Windows | Windows lacks system IANA tzdata by default. | Run `pip install tzdata` inside `.venv`. |
| `'make' is not recognized` on Windows | GNU Make is not installed on Windows by default. | Use the plain `python -m expiry ...` commands in Section 2, or install `mingw32-make`. |
| `ModuleNotFoundError: No module named 'yaml'` | A new terminal tab used global Python instead of `.venv`. | Run `.\.venv\Scripts\Activate.ps1` in that tab (macOS/Linux: `source .venv/bin/activate`), or prefix with `.\.venv\Scripts\python.exe -m expiry ...`. |
| Browser shows stale UI after pulling updates | Browser served a cached `app.js` or `styles.css`. | Restart the server (`Ctrl+C`, re-run) and hard-refresh the page with `Ctrl+F5`. |
| `Failure proven — N failure(s) found` after ticking extra Oracle C boxes | Counts `1` daily scan break plus `(failing invariants × risky dates)` cards; rules like `tz_aware_iso_datetime` fail on plain `YYYY-MM-DD` strings. | Uncheck invariants that do not match the function's return type, or click **Load Buggy Demo (add_months)** to reset. |
| Untracked `results/audit.jsonl` or `results/reports/` in `git status` | Local runtime output written when you run the web UI and replay commands. | Normal — do not commit them. |
| `time.tzset()` differences on Windows fallback | `time.tzset()` is POSIX-only; local subprocess fallback on Windows cannot shift the OS timezone. | Run with Docker (`doomsday-clock-sandbox` runs Linux). |

---

## 6. Security

- **`.env` is ignored by git** (verified via `git check-ignore .env`). Never commit `.env` or paste API keys into tracked files.
- **Rotate or delete** your API key in Google AI Studio once you finish testing.
- **Secret scrubbing:** `expiry/llm/scrubber.py` strips common API key, token, and password patterns before any prompt reaches an LLM or `feedback.jsonl`.
- **Isolated sandbox:** Untrusted code executes inside Docker as non-root (`10001:10001`) with `--network none`, `--read-only`, `--tmpfs /tmp`, `--memory 256m`, `--cpus 0.5`, `--pids-limit 64`, `--cap-drop ALL`, `--security-opt no-new-privileges`, and a 20s timeout.
- **Refusal rule:** If Docker is unavailable, Expiry Date refuses to run untrusted code unless you deliberately set `ALLOW_UNSAFE_SUBPROCESS=1`.
