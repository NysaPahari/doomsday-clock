# Decisions

## Phase 1

- **JSON stdin/stdout harness protocol (no host bind-mounts):** `DockerSandboxRunner` sends the `SandboxRequest` JSON payload to `/app/harness.py` over `stdin` and reads a single JSON result line from `stdout` (while redirecting candidate `stdout`/`stderr` into `StringIO` buffers). This avoids host path translation issues across Windows/WSL2/Linux and prevents untrusted code from writing to any mounted host directory.
- **Container cleanup on timeout:** Each container is named `expiry-sandbox-<uuid>`. On `subprocess.TimeoutExpired`, `docker rm -f <name>` is invoked so timed-out containers are terminated immediately rather than lingering in the background.
- **Cross-platform `Makefile`:** Added `OS=Windows_NT` detection so `mingw32-make` works natively on Windows alongside GNU `make` on POSIX systems.
- **Time-zone application:** `harness.py` validates `tz` with `ZoneInfo(tz)`, converts aware `frozen_time` values via `.astimezone(ZoneInfo(tz))` so `time_machine.travel` applies the target local timezone to `date.today()` and `datetime.now()`, and also sets `TZ` + `time.tzset()` when available (POSIX/Docker).
- **Docker test gating:** `@pytest.mark.docker` tests skip with an explicit message if Docker is unavailable, or fail hard when `EXPIRY_REQUIRE_DOCKER=1` is set. All 11 tests (including all 3 live Docker container tests) passed against `expiry-sandbox:latest`.

## Phase 2

- **Invariant shorthand and registry:** `InvariantSpec` accepts either a string name (`non_negative`) or `{name, params}` mapping in YAML, backed by `INVARIANT_REGISTRY` in `expiry/oracles/invariants.py`.
- **Differential type+value comparison:** Oracle B compares both `return_type` and `return_value` so Python `bool`/`int` aliasing (`True == 1`) cannot pass differential checks.
- **Oracle E warnings:** Implemented via Python `ast` inspection (hardcoded years `2020..2099`, ISO date literals, `utcnow`/`utcfromtimestamp`, approximate `timedelta(days=30|365)`, and naive `now()`/`today()` mixed with aware APIs). All Oracle E findings set `is_warning=True` and `passed=True` so warnings never fail `OracleReport.passed`.
- **Validity test execution:** `tests/test_tasks_validity.py` executes both `reference_solution` and `naive_solution` via `ALLOW_UNSAFE_SUBPROCESS=1` so `make check` runs without requiring Docker, while `tests/test_sandbox.py` continues to verify Docker isolation separately.

## Housekeeping (Naming)

- **Repository and package naming:** Set distribution name to `doomsday-clock` in `pyproject.toml`, Docker sandbox image to `doomsday-clock-sandbox` across `Makefile`, `expiry/sandbox/runner.py`, and tests, while keeping the display title `Expiry Date`, tagline `the Doomsday Clock for AI-written code`, and Python import package `expiry`.

## Phase 3

- **Platform-independent naive failures:** Because `time.tzset()` is unavailable on Windows under `ALLOW_UNSAFE_SUBPROCESS=1`, naive solutions that only fail Oracle D (timezone drift) would not fail on Windows without Docker. Every naive solution in the 15 new tasks therefore exhibits a real, platform-independent date/time bug (e.g. `year % 4 == 0` on `2100-02-28`, `weekday() <= 5`, `strftime("%W")`, 32-bit Y2038 wrap, naive wall-clock subtraction across US DST, missing `max(0, ...)` or `astimezone(ZoneInfo("Asia/Kolkata"))`), while still failing Oracle D in Linux/Docker where applicable.
- **Risky instants coverage:** Across the 20 tasks, cases cover year ends (`2027-12-31T23:30:00+00:00`), leap day (`2028-02-29`), non-leap century (`2100-02-28`), US DST spring-forward (`2028-03-12`) and fall-back (`2028-11-05`), Y2038 (`2038-01-19T03:14:07+00:00` / `04:00:00+00:00`), and `2027-06-30T20:00:00+00:00`.

## Phase 4

- **LLM provider routing and env-only credentials:** `build_provider()` accepts `<provider>:<model>` or `<provider>` aliases (`anthropic`, `openai`, `mock`) and resolves model IDs and API keys exclusively from environment variables (`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL`). All live requests force `temperature=0.0` and run `scrub_secrets()` before sending text.
- **Disk cache location:** `DiskLLMCache` stores content-addressed JSON entries under `.expiry_cache/` (overridable via `EXPIRY_CACHE_DIR`), keyed by SHA-256 of canonical `(provider, model, prompt, params)` including `temperature`, `max_tokens`, and `system_prompt`. `.expiry_cache/` is gitignored.
- **Bench artifacts & `--smoke`:** `python -m expiry bench` writes `raw.jsonl`, `summary.json`, and `summary.md` under `results/runs/<timestamp>/` with Wilson 95% intervals (`z=1.96`) for failure rates and per-oracle breakdown, plus median earliest failing date. `--smoke` limits execution to the first 2 tasks x 1 sample for cheap live-key verification.

## Phase 5

- **Single-process daily scan:** `harness.py` supports `mode="scan"` to iterate daily from `2027-01-01` through `2040-12-31` (5,114 days) inside a single sandbox process using `time_machine.travel`, stopping on the earliest failing date rather than launching 5,114 separate containers/subprocesses.
- **Human approval gate:** `propose_analysis()` scrubs secrets via `expiry/safety/scrubber.py` and always returns `AnalysisProposal(approved=False)`. `scan_earliest_failure()` enforces `require_approved(proposal)` when given a proposal, raising `ApprovalRequiredError` until `approve_proposal()` is called.
- **Replay reports:** `shrink_failing_input()` minimizes failing `args`/`kwargs`, and `ReplayReport` JSON files are persisted under `results/reports/<report_id>.json` for deterministic `python -m expiry replay <report_id> <case_id>`.

## Phase 6

- **Strict no-reference-leakage in `fixer.py`:** `build_fixer_prompt()` constructs prompts solely from the task title/entrypoint/prompt, the secret-scrubbed failing code, and the failing `OracleFinding` entries; `task.reference_solution` is never passed to the fixer LLM.
- **Held-out retesting:** `propose_fix()` evaluates the candidate repair against both the original `TaskSpec` cases and `build_held_out_cases(task)` (`2029-12-31T23:45:00+00:00`, `2032-02-29T23:30:00+00:00`, `2038-01-19T03:15:00+00:00`), requiring both to pass for `repair_succeeded=True`.
- **Approval gate & bench metric:** `apply_fix()` raises `FixApprovalRequiredError` unless `approve_fix()` has been called, logging `fix_proposed`, `fix_approved`, and `fix_applied` to `AuditLogger`. `bench.py` adds `--repair` and `ModelSummary.repair_success_rate` with Wilson 95% intervals.

## Phase 7

- **Deterministic offline demo (`make demo`):** Committed 6 pre-recorded JSON cache entries in `demo_cache/` generated via `seed_demo_cache()` for the buggy `add_months` example (`mock:demo-offline`). Synthetic user tasks use `user_<entrypoint>` as their ID so cache keys remain identical across server restarts in `LLM_MODE=replay`.
- **User-code evaluation without a reference solution:** For user-pasted code in the web UI, the server runs the single-process 2027–2040 daily scan plus Oracles A, C, D, and E (without comparing against a reference solution) and evaluates suggested fixes on both the original cases and held-out dates (`2032-02-29`, `2038-01-19`).
- **Accessibility:** Vanilla HTML/CSS/JS with no build step; every status indicator pairs an `aria-hidden` icon with explicit text, includes skip-to-content link, semantic landmarks, `aria-live="polite"` status banner, `:focus-visible` outlines, ArrowLeft/ArrowRight navigation across timeline markers, and AA-contrast colours.

## Phase 8

- **No fabricated benchmark numbers:** `README.md` and `docs/MODELS_AND_DATA.md` use the explicit placeholder `[RESULTS PENDING: run make bench]` until a live benchmark run is executed.
- **CI workflow:** `.github/workflows/ci.yml` runs `ruff check .`, `ruff format --check .`, and `pytest` in mock mode (`LLM_MODE=mock`, `ALLOW_UNSAFE_SUBPROCESS=1`) across Python 3.11 and 3.12.
- **Final pass verification:** `mingw32-make check` passed (81 passed, 3 skipped `@pytest.mark.docker`), live `make demo` server responded HTTP 200 on `/`, `/results`, `/api/health`, `/api/demo` in `replay` mode, fresh-clone test passed lint + offline demo/CLI/accessibility tests, and git history audit confirmed 0 `.env` files and 0 real secrets.

## Gemini OpenAI-Compatible Setup

- **Endpoint & configuration:** Configured `OpenAICompatibleProvider` to default to `https://generativelanguage.googleapis.com/v1beta/openai/` for `gemini-*` models (and via `OPENAI_BASE_URL` / `OPENAI_API_KEY` from `.env`). Helper tasks (analyzer, explainer, fixer) all resolve their default model from one place: `expiry/llm/config.py:get_helper_model()` (`EXPIRY_HELPER_MODEL`, default `gemini-helium`).
- **Temperature & reasoning depth (per Google AI docs `ai.google.dev/gemini-api/docs/openai`):**
  - Google documents `1.0` as the recommended default temperature for Gemini 4 reasoning models (`gemini-helium`, `gemini-4-neon`), while `0.0` is suited for deterministic extraction/helper calls. Benchmark code generation therefore uses `DEFAULT_BENCH_TEMPERATURE = 1.0` (with `sample_index` hashed in the cache key for independent samples), while analyzer, explainer, and fixer stay at `0.0`.
  - Google's OpenAI compatibility layer supports `reasoning_effort` (`low`, `medium`, `high`; `minimal` is only supported on `gemini-helium` and returns HTTP 400 on `gemini-4-neon`). Benchmark generation sets `reasoning_effort="medium"` (configurable via `EXPIRY_REASONING_EFFORT`) to balance quality, latency, and cost across both models.
- **Resilience:** `OpenAICompatibleProvider` retries HTTP `429`/`503` with exponential backoff (honoring `Retry-After`), `bench` defaults to `--jobs 2` to avoid rate limits, empty/blocked responses (`finish_reason` `content_filter`/`safety` or blank content) are recorded as failed Oracle A generations without crashing, and exact model IDs are written to `raw.jsonl`, `summary.json`, and `summary.md`.

## Phase 9

- **Non-determinism handling (`inconclusive` verdict):** `harness.py` supports `check_determinism=True` (enabled on the first case in `run_oracles()`), executing the candidate twice at the exact same frozen timestamp and time zone inside the same process. If outputs or types differ, `SandboxResult.status` and `OracleReport.verdict` report `"inconclusive"` instead of guessing.
- **Input and output caps:** `DockerSandboxRunner.run()` rejects empty code (`EmptyCodeError`) and inputs > 256 KB (`InputTooLargeError`) before launching a container/subprocess; `harness.py` truncates `stdout`/`stderr` at `65,536` chars (`[output truncated]`).
- **Prompt-injection defence:** `expiry/analyzer.py` wraps untrusted user code in `<UNTRUSTED_CODE>...</UNTRUSTED_CODE>` with a data-only system/user instruction, attaches non-removable `BASELINE_RULES` (`crash_and_timeout`, `timezone_metamorphic`, `differential_when_reference_exists`), and prevents LLM output from disabling `tz_invariant` or emptying `risky_dates`. `demo_cache/` was re-seeded to match the delimited prompt.
- **Live vs Recorded badge:** Server endpoints expose `response_source` (`recorded` | `live` | `mock`), and `expiry/web/index.html` + `app.js` render a visible header badge (`Recorded demo` vs `Live`) using both icon and text.


## Phase 10
- **Deterministic `--no-llm` baseline:** Implemented in `expiry/baseline.py` (`FIXED_RISKY_DATES`, `FIXED_TIMEZONES`, `build_baseline_cases`, `run_no_llm_baseline`) and exposed via `propose_analysis(..., no_llm=True)` and `python -m expiry analyze --no-llm`. Runs zero LLM calls.
- **Three-way ablation (`python -m expiry ablate` / `make ablate`):** Implemented in `expiry/ablate.py` comparing (a) no-LLM baseline, (b) baseline + LLM-proposed rules/dates, and (c) full pipeline with repair on the same cached `raw.jsonl` samples, reporting failures found, LLM-only failures, false alarms (evaluated against each task's reference solution), and repair success rate with Wilson 95% intervals to `results/ablation/summary.md` and `summary.json`.
- **Structured-output validation with fallback:** Implemented in `expiry/llm/structured.py` (`AnalyzerProposalPayload`, `generate_structured`) with Pydantic validation, one strict JSON-only retry (`params={"retry": 1}`), and fallback to baseline defaults without crashing. Initial attempt prompt/params are unchanged so `demo_cache/` hashes remain valid.
- **Explainer grounding check:** Implemented `is_explanation_grounded` and `template_explanation` in `expiry/explainer.py`, rejecting any LLM explanation that mentions ISO dates, numbers, or backticked identifiers absent from the run data (including `allowed_values` such as the tested source code and args) and falling back to a deterministic template sentence.
- **Why GenAI doc:** Added `docs/WHY_GENAI.md` with `[RESULTS PENDING: run make ablate]` placeholder (no fabricated numbers) and explicit ranking of GenAI's four roles (risky-date selection and plain-language explanation as least necessary; task-specific rule proposal as conditionally useful; repair with held-out retesting as most distinctively GenAI).


## Phase 11
- **Per-call usage tracking & `prices.yaml`:** `LLMProvider.generate` records `model`, `input_tokens`, `output_tokens`, `latency_ms`, and `cache_hit` in disk cache metadata and in the append-only audit log (`llm_call` event when `audit_logger` is passed or `EXPIRY_AUDIT_LOG` is set). Added `prices.yaml` with explicit `null` placeholders (`verified: false`, marked "verify before use") and `expiry/llm/pricing.py` so no prices are ever hardcoded from memory.
- **Cost & latency report:** Extended `EvaluationRecord`, `BenchSummary`, and `render_summary_markdown` with token totals, estimated USD cost (or `"unconfigured (prices.yaml)"`), wall-clock time per task / per model / full run, and sandbox vs. model wait time share.
- **Concurrency & retry backoff:** Added a `threading.BoundedSemaphore` cap (`max_concurrent_sandboxes`, `--max-sandboxes`, default `EXPIRY_MAX_SANDBOXES=4`) in `DockerSandboxRunner`, added HTTP 429/5xx exponential backoff to `AnthropicProvider` (matching `OpenAICompatibleProvider`), and reported honest observed speed-up (`sum(sample_wall_ms) / run_wall_ms`) in `summary.md`.
- **Fast mode (`--fast`) and PR check CLI:** Added `expiry/fast.py` (`python -m expiry check <file> [--no-llm | --fast] [--json]`) and `expiry bench --fast` (baseline + at most one LLM call per sample, suppressing extra repair calls).
- **Example PR check & scaling docs:** Added `.github/workflows/doomsday-clock-check.yml` (runs `--no-llm` baseline with zero keys and comments the earliest failing date on PRs) and `docs/SCALING.md` with placeholder worked estimates and concrete next steps (queue+worker pool, warm container pool, code-hash verdict cache, on-premises model option).


## Phase 12
- **Trust panel & `strings.json`:** Added `TrustSummary` to `RunResponse` (`what_was_tested`, `what_was_not_tested`, `where_ai_was_involved`, `what_was_measured_by_code`), rendered `#trust-panel` on every result in `expiry/web/index.html` + `app.js`, and centralized UI strings in `expiry/web/strings.json` for future translation.
- **Plain-language confidence labels:** Added `verdict_status` and `confidence_label` on `RunResponse` with the four exact labels ("Failure proven (replay it yourself)", "Warning (stale-assumption pattern, not proven)", "No failure found (not a safety guarantee)", "Inconclusive"), rendered with icon + text in the UI.
- **Simple vs Advanced mode:** Added `#view-mode-toggle` (`aria-pressed`) in the header switching between Simple mode (showing the Doomsday Clock card, plain-language impact, trust summary, and fix approval while hiding `.advanced-only` technical details) and Advanced mode.
- **Feedback loop (`feedback.jsonl`):** Added `POST /api/feedback` (scrubs secrets, appends to `feedback.jsonl`, logs `wrong_result_reported` in the audit log) and a visible "Report a wrong result" button + inline form on every result.
- **Automated accessibility checks:** Added `tests/test_web_accessibility.py` verifying WCAG 2.1 AA contrast ratios (>=4.5:1) via relative luminance math on all CSS tokens, semantic landmarks/ARIA/labels across `index.html` and `results.html`, keyboard/focus/reduced-motion rules, 200% zoom layout safety (adding `flex-wrap: wrap` to `.nav-list` and `overflow-wrap: break-word` to `.card`), and `strings.json` completeness. Note: chose pure-Python WCAG/HTML/CSS automated checks rather than requiring a Playwright browser download so CI stays fast and 100% offline-reproducible.
- **Fairness and Trust doc:** Added `docs/FAIRNESS_AND_TRUST.md` explaining that the tool tests code (not people), while stating real risks (LLM errors, author task-selection bias including IST/Indian fiscal year vs non-Gregorian calendars, and pure-Python sandbox scope).


## Phase 13
- **Tool comparison (`docs/COMPARISON.md`):** Contrasted Expiry Date with linters/static analysers, property-based testing (Hypothesis), clock-mocking libraries (`time-machine`, `freezegun`), and LLM code reviewers, stating what each category does better and marking uncertain version-specific details with `[VERIFY]`.
- **User validation template (`docs/USER_VALIDATION.md`):** Created a strict template only (target users, 5 interview questions, 3-task usability script, and empty results table) with zero fabricated findings or quotes.
- **Constructed examples (`examples/`):** Added 3 realistic constructed scenarios (`subscription_renewal.md`, `exam_deadline_reminder.md`, `medicine_reminder.md`) explicitly marked as constructed examples (not real incidents), with every reported failure verified by executing the buggy snippets through Expiry Date's oracles.


## Phase 15
- **Judge-ready runbook (`RUNNING.md`):** Created cross-platform (Windows/macOS/Linux) `RUNNING.md` linked from the first screen of `README.md`, with both `make` and plain `python -m expiry ...` commands, Options A (offline replay), B (offline demo), and C (live key via `aistudio.google.com`), tested benchmark model IDs (`gemini-3.5-flash-lite`, `gemini-helium`, run date `2026-12-26`), troubleshooting table, and security section.
- **Strict replay mode & `.env.example`:** Updated `LLMCacheMissError` wording to `"not in cache; run with LLM_MODE=live and your own key"` and added `tests/test_replay_strict.py` mocking `httpx.post` to fail if called in replay mode. Confirmed `.gitignore` ignores `.env` while tracking `.expiry_cache/` and `results/`; updated `.env.example` to explicit placeholders (`OPENAI_API_KEY=your-gemini-api-key-here`).
- **One-command judge verification:** Added `expiry/judge.py`, `python -m expiry judge`, and `make judge` (offline reproduction + 20-task validity tests + offline demo server health check), printing PASS/FAIL per step.
- **Secret scan & fresh-clone test:** Scanned tracked working tree and `git log -p --all` (0 real credentials found; only synthetic `sk-` test fixtures in `tests/`). Verified a fresh clone without `.env` and with `OPENAI_BASE_URL=http://127.0.0.1:9` (blocked): Option A reproduced `gemini-3.5-flash-lite` (`1/20` failed, `5.0%`, `2028-03-12T08:00:00+00:00`, `4,635` tokens, `20/20` cache hits) inside Docker in `7m57s`, and Option B returned HTTP 200 with `response_source=recorded`. Updated `RUNNING.md` timing estimate to match the measured Docker run.


## Post-Audit Benchmark Integrity Fix (Supersedes Earlier Summary)
- **Root cause:** Earlier summaries (including the initial `results/runs/20261226T112251Z/summary.md`) counted HTTP 429 quota errors and empty/blocked LLM responses as Oracle A code failures (`8/20 = 40.0%` for `gemini-helium`), inflating failure rates with infrastructure/quota errors.
- **Fix (authorized by project owner):** Added explicit per-result status (`pass`, `fail`, `generation_error`) in `expiry/runner.py` and updated `expiry/bench.py`, `expiry/ablate.py`, and `expiry/web/results.js` so `generation_error` is never counted as a code failure, failure rates and Wilson 95% CIs are computed strictly over **completed** generations, and any model exceeding 10% generation errors triggers a prominent `INCOMPLETE COMPARISON` warning.
- **Superseding summary:** Regenerated `results/runs/20261226T112251Z/summary.md` and `summary.json` offline directly from the untouched `raw.jsonl` (`gemini-helium`: `12/20` completed, `0/12 0.0% (0.0%–24.2%)`, `8 (40.0%) INCOMPLETE`; `gemini-3.5-flash-lite`: `20/20` completed, `1/20 5.0% (0.9%–23.6%)`, `0 (0.0%)` generation errors, `0/1` repair). This commit supersedes the earlier summary.


## Phase 14
- **AST mutation testing (`expiry/mutate.py`, `python -m expiry mutate`, `make mutate`):** Implemented 8 realistic date/timezone AST mutation operators (`numeric_const_shift`, `swap_add_sub`, `month_to_30_days`, `drop_month_end_clamp`, `naive_datetime`, `swap_lte_lt`, `utcnow_or_local_date`, `hardcode_year`) evaluated inside Docker (`TZ=UTC`) with Wilson 95% CIs and per-oracle kill counts. Measured run (`--jobs 2 --max-per-task 3` across all 20 core tasks): **55 generated, 37 killed, 18 survived (67.3%, 95% CI 54.1%–78.2%)**. All 18 survivors are listed untouched in `results/mutation/survivors.md` with a blank `My Classification` column for manual review.
- **Extended suite (`tasks_extended/`):** Added 8 realistic tasks (`recurring_monthly_31st`, `last_friday_of_month`, `iso_week_year_boundary`, `dst_fold_ambiguity`, `age_on_feb_29`, `business_days_with_holidays`, `indian_fiscal_quarter`, `meeting_invite_tz_convert`), verified `9/9` passing in Docker (`tests/test_extended_tasks_validity.py`). Kept strictly separate from `tasks/` (20 core tasks) and tagged `suite="core"` vs `suite="extended"` in `BenchSummary` and `expiry/web/results.js`.
- **Docker probe timeout:** Raised `docker_available` default timeout from `5.0s` to `15.0s` in `expiry/sandbox/runner.py` to prevent transient `docker info` timeouts under parallel mutation load on Windows Docker Desktop.


## Ablation Helper Model Choice (2026-12-27)
- Switched `DEFAULT_HELPER_MODEL` in `expiry/llm/config.py` from `gemini-helium` to `gemini-3.5-flash-lite` for the analyzer, explainer, and fixer because `gemini-helium`'s free-tier daily quota was exhausted (`HTTP 429`), while `gemini-3.5-flash-lite` had headroom and completed 20/20 benchmark tasks.
- Configured `make ablate` in `Makefile` to run on `results/runs/20261226T120913Z/raw.jsonl` (`--max-samples 10 --mode replay`) so offline ablation verification succeeds with zero network calls and zero API keys.
