# Phase progress

- [x] Phase 1: Walking skeleton (scaffold, Makefile, CLI, hardened Docker sandbox, frozen-time harness, isolation/timeout/freeze tests)
- [x] Phase 2: Task schema, YAML loader, Oracles A-E, invariant library, first 5 tasks, and reference-vs-naive validity tests
- [x] Phase 3: Remaining 15 tasks (20 total) with risky-instant cases and full validity suite
- [x] Phase 4: LLM provider interface, disk cache, Anthropic & OpenAI-compatible providers, runner, bench with Wilson intervals, reproduce target, `.env.example`, and mock-mode E2E tests
- [x] Phase 5: Secret scrubber, append-only audit log, analyzer proposals with human approval gate, single-process daily scan (2027-01-01..2040-12-31), shrinker + `expiry replay`, and plain-language impact explainer
- [x] Phase 6: Fixer with held-out retesting, no-reference-leakage guarantee, human approval gate + audit log, and `bench.py` repair success rate with Wilson 95% intervals
- [x] Phase 7: FastAPI server, vanilla HTML/CSS/JS frontend (rule approval, 2027-2040 timeline, failure cards, fix diff + approval, benchmark results page), offline reproducible `make demo` with `demo_cache/`, and accessibility pass
- [x] Phase 8: Documentation (`README.md`, `docs/ARCHITECTURE.md`, `docs/RESPONSIBLE_AI.md`, `docs/MODELS_AND_DATA.md`, `LICENSE`), GitHub Actions CI workflow, final verification pass (`make check`, `make demo`, fresh clone, secret history audit), and `v0.1.0` release tag
- [x] Phase 9: Honest status table (`docs/HONEST_STATUS.md`), Live vs Recorded demo UI badge, robustness suite + `inconclusive` verdict, mandatory baseline rules + prompt-injection defence, and README limitations
- [x] Phase 10: `--no-llm` deterministic baseline mode, `python -m expiry ablate` three-way comparison with Wilson 95% intervals, Pydantic structured-output validation with retry + fallback, explainer grounding check + template fallback, and `docs/WHY_GENAI.md`
- [x] Phase 11: Per-call LLM usage metadata + audit log + `prices.yaml` placeholders, Cost & Latency bench report (per task, per model, full run, sandbox vs model share), parallel sandbox semaphore + provider retry backoff + honest speed-up, `--fast` CLI path (`expiry check` & `expiry bench --fast`), example PR check workflow (`.github/workflows/doomsday-clock-check.yml`), and `docs/SCALING.md`
- [x] Phase 12: Trust panel on every result, plain-language confidence labels, Simple vs Advanced mode toggle, "Report a wrong result" button (`feedback.jsonl`), `strings.json` i18n catalog, automated accessibility checks (WCAG AA contrast, ARIA, keyboard/focus, reduced-motion, 200% zoom), and `docs/FAIRNESS_AND_TRUST.md`
- [x] Phase 13: Fair tool comparison (`docs/COMPARISON.md`), empty user validation session template (`docs/USER_VALIDATION.md`), and 3 constructed examples (`examples/` — subscription renewal, exam deadline reminder, medicine reminder) with measured oracle failure outputs
