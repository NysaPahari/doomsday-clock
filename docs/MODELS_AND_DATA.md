# Models, Libraries & Data

## LLM Providers & Determinism

Expiry Date routes all LLM calls through a single interface (`expiry/llm/`) supporting:

- **Anthropic Messages API** (`AnthropicProvider`)
- **OpenAI-compatible Chat Completions API** (`OpenAICompatibleProvider`)
- **Offline Mock Provider** (`MockLLMProvider`)

Model IDs and API keys are loaded strictly from environment variables (see `.env.example`) — never hardcoded in source code. Every live request uses `temperature=0.0`, scrubs secrets before transmission, and caches responses on disk keyed by `SHA-256(provider, model, prompt, params)`.

Execution modes (`LLM_MODE`):
- `live`: calls the configured provider API on cache miss and writes results to disk.
- `replay`: offline mode; reads strictly from the disk cache and raises `LLMCacheMissError` on any miss.
- `mock`: offline deterministic mode used by unit tests and CI.

## Benchmark Results

Measured run `20261228T144244Z` (`results/runs/20261228T144244Z/summary.md`, date: `2026-12-28`, models: `gemini-helium`, `gemini-3.5-flash-lite`, 20 tasks × 1 sample, reproduced offline via `LLM_MODE=replay python -m expiry bench --models gemini-helium,gemini-3.5-flash-lite --samples 1 --tasks all --repair --jobs 2 --mode replay`):

| Model | Completed / Total | Failure Rate (95% Wilson CI) | Generation Errors | Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | Median Earliest Failing Date | Repair Success (95% Wilson CI) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gemini-helium` | 20/20 | 0/20 0.0% (0.0%–16.1%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `—` | — |
| `gemini-3.5-flash-lite` | 20/20 | 1/20 5.0% (0.9%–23.6%) | 0 (0.0%) | 0 (0.0%) | 1 (5.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `2028-03-12T08:00:00+00:00` | 0/1 0.0% (0.0%–79.3%) |

## Third-Party Libraries & Licenses

| Library | Purpose | License |
| --- | --- | --- |
| Python 3.11+ | Runtime | PSF License |
| FastAPI | HTTP API server | MIT |
| Uvicorn | ASGI server | BSD-3-Clause |
| Pydantic | Data validation & schemas | MIT |
| PyYAML | Task YAML loading | MIT |
| httpx | HTTP client for LLM providers & tests | BSD-3-Clause |
| time-machine | Deterministic frozen-time simulation | MIT |
| tzdata | IANA time-zone database | Apache-2.0 |
| pytest | Test runner | MIT |
| ruff | Linter & formatter | MIT |

## Task Dataset & Privacy

- All 20 benchmark tasks in `tasks/*.yaml` are **self-authored** synthetic date and time-zone programming problems (`add_months`, `subscription_renewal`, `calculate_age`, `trial_expiry`, `midnight_rollover_ist`, `days_until_deadline`, `is_business_day`, `next_weekday`, `elapsed_working_days`, `billing_cycle_end`, `last_day_of_month`, `iso_week_number`, `quarter_of_year`, `indian_fiscal_year`, `age_in_months`, `session_expiry`, `unix_timestamp_2038`, `medicine_reminder_times`, `duration_between_local_times`, `countdown_to_event`).
- **No personal data:** The repository contains no personally identifiable information (PII), user logs, or third-party proprietary datasets.
- **Pre-recorded demo cache (`demo_cache/`):** Contains 6 deterministic synthetic JSON responses for the built-in `add_months` demo so `make demo` runs offline and identically every time.
