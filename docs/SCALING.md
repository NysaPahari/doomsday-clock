# Scaling Expiry Date

This document explains how Expiry Date's cost and latency scale with the number of checked code samples (`N`), how to estimate spend using only measured run numbers and your verified `prices.yaml`, and the concrete engineering steps required to scale beyond a single developer machine or CI runner.

## Cost to Check `N` Code Samples (Worked Estimate)

> **Honesty rule:** No fabricated prices, token counts, or timings appear below. Populate `prices.yaml` with verified provider rates (`verified: true`) and run `make bench` to replace the placeholders with measured numbers from `results/runs/<timestamp>/summary.md`.

### Measured Inputs

Measured from complete run `20261228T144244Z` (`results/runs/20261228T144244Z/summary.md`, date: `2026-12-28`, models: `gemini-helium`, `gemini-3.5-flash-lite`, `40/40` cached replay in Docker with `--jobs 2`):

- **Full run tokens:** `5,188` input / `4,753` output (`9,941` total across 40 completed generations)
- **Estimated full run cost:** `unconfigured (prices.yaml)` (`[RESULTS PENDING: verify prices.yaml]`)
- **Full run wall-clock time (replay, `--jobs 2`):** `575.69s` (observed speed-up `1.90x`, max `4` parallel sandboxes)
- **Time share (replay):** `100.0%` sandbox (`1093.33s`) vs `0.0%` model (`0.09s`); in live run `20261227T080739Z` (`8` live calls), `54.7%` sandbox (`863.34s`) vs `45.3%` model (`714.65s`).

| Model | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time (Replay) | Sandbox Share | Model Share | Cache Hits/Misses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini-helium` | 2,957 | 2,349 | unconfigured (`prices.yaml`) | 566.85s | 100.0% | 0.0% | 20/0 |
| `gemini-3.5-flash-lite` | 2,231 | 2,404 | unconfigured (`prices.yaml`) | 526.57s | 100.0% | 0.0% | 20/0 |

Once verified rates are added to `prices.yaml`, compute cost using:
- `T_in` = mean input tokens per LLM call
- `T_out` = mean output tokens per LLM call
- `P_in` = verified input price per 1M tokens from `prices.yaml` (USD)
- `P_out` = verified output price per 1M tokens from `prices.yaml` (USD)
- `L_sb` = mean sandbox wall-clock time per sample (seconds)
- `L_llm` = mean model wait time per LLM call (seconds)
- `S_par` = observed parallel speed-up at `--jobs J --max-sandboxes K`

### Formula by Execution Mode

| Mode | LLM Calls for `N` Samples | Estimated LLM Cost (USD) | Estimated Wall-Clock Time |
| --- | --- | --- | --- |
| `--no-llm` (PR baseline) | `0` | `$0.00` (compute only) | `(N * L_sb) / S_par` |
| `--fast` (baseline + <=1 LLM call/sample) | `<= N` (only on failing samples for `check`, or `N` for `bench`) | `N * (T_in * P_in + T_out * P_out) / 1_000_000` | `N * (L_sb + L_llm) / S_par` |
| Full pipeline (analyze + explain + repair) | `<= 3N` (1 analyze + up to 1 explain + up to 1 repair per failing sample) | `calls * (T_in * P_in + T_out * P_out) / 1_000_000` | `(N * L_sb_full + calls * L_llm) / S_par` |

### Worked Example Table (`N = 10`, `100`, `1,000`, `10,000`)

| `N` Samples | `--no-llm` LLM Cost | `--fast` LLM Cost | Full Pipeline LLM Cost | Wall-Clock (`--jobs J`) |
| ---: | ---: | --- | --- | --- |
| `10` | `$0.00` | `[RESULTS PENDING]` | `[RESULTS PENDING]` | `[RESULTS PENDING]` |
| `100` | `$0.00` | `[RESULTS PENDING]` | `[RESULTS PENDING]` | `[RESULTS PENDING]` |
| `1,000` | `$0.00` | `[RESULTS PENDING]` | `[RESULTS PENDING]` | `[RESULTS PENDING]` |
| `10,000` | `$0.00` | `[RESULTS PENDING]` | `[RESULTS PENDING]` | `[RESULTS PENDING]` |

To keep CI spend at zero while still catching leap-day, month-end, DST, and 2038 bugs on every pull request, run `.github/workflows/doomsday-clock-check.yml` in `--no-llm` mode and reserve `--fast` or full repair runs for failing PRs or nightly batches.

## Current Concurrency & Rate-Limit Controls

- `--jobs` bounds worker threads in `expiry bench` (default: `2`).
- `--max-sandboxes` (or `EXPIRY_MAX_SANDBOXES`, default: `4`) enforces a semaphore cap on concurrent Docker containers inside `DockerSandboxRunner`, preventing host CPU/memory exhaustion even when `--jobs` is raised.
- Both `OpenAICompatibleProvider` and `AnthropicProvider` retry HTTP `429` and `5xx` responses with exponential backoff (respecting `Retry-After` when present).
- `summary.md` reports sandbox vs. model wait time share and observed speed-up (`sum(sample_wall_ms) / run_wall_ms`) honestly, noting that API rate limits and sandbox caps bound real-world speed-up.

## Concrete Next Steps for Production Scale

### 1. Queue + Worker Pool
Replace the in-process `ThreadPoolExecutor` with a durable job queue (e.g., Redis/Valkey + RQ/Celery or Cloud Tasks) and stateless worker replicas:
- Decouples PR webhook/API latency from sandbox execution time.
- Supports per-tenant concurrency quotas, dead-letter queues for repeatedly failing jobs, and horizontal autoscaling based on queue depth.
- Preserves the append-only audit log by shipping JSONL events to centralized log storage.

### 2. Warm Container Pool
Currently, each sandbox invocation runs `docker run --rm ...`, paying container cold-start overhead on every case batch.
- Pre-warm a pool of idle `doomsday-clock-sandbox` containers (still `--network none`, `--read-only`, non-root, `--cap-drop ALL`, `no-new-privileges`, memory/CPU/PID capped) that accept one job over stdin/stdout and are **destroyed immediately after a single untrusted execution** (never reused across untrusted submissions, preserving isolation while moving startup latency off the critical path).
- Combine with the existing single-process daily scan (`mode="scan"`) so thousands of dates execute inside one container lifecycle.

### 3. Caching by Code Hash
Currently, LLM responses are cached by `SHA-256(provider, model, prompt, params)` in `.expiry_cache/`.
- Add a **sandbox verdict cache** keyed by `SHA-256(normalized_ast_or_source, entrypoint, args, kwargs, risky_dates, invariants, sandbox_image_digest)`.
- In CI monorepos, unchanged functions across commits hit the verdict cache in milliseconds with zero container launches and zero LLM calls.
- Invalidate automatically whenever the sandbox image digest or oracle version changes.

### 4. On-Premises / Self-Hosted Model Option for Privacy
For organizations that cannot send proprietary source code to third-party LLM APIs:
- `OpenAICompatibleProvider` already accepts any `OPENAI_BASE_URL` and `OPENAI_MODEL`, allowing drop-in routing to a local or VPC-hosted OpenAI-compatible server (e.g., vLLM, Ollama, TGI) with zero code changes.
- Keep `scrub_secrets()` enabled in front of even on-premises models, and use `--no-llm` mode when policy forbids any model invocation on sensitive repositories.

## Limitations

- Expiry Date supports **Python only** and simulates Python-level clock reads only (`time-machine`).
- A clean result means no failure was found under the tested dates, time zones, and oracles—never a formal guarantee of correctness or safety.
