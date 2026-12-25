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

[RESULTS PENDING: run make bench]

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
