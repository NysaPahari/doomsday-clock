Project: Expiry Date (repo: doomsday-clock), the Doomsday Clock for AI-written code.
It stress-tests AI-written Python code under simulated dates and time zones, reports the earliest failing date with a minimal replayable example, proposes a fix, and retests it. Verdicts come from EXECUTING code, never from an LLM judging code.

Stack: Python 3.11+, FastAPI, vanilla HTML/CSS/JS (no build step), pytest, ruff, pydantic, PyYAML, time-machine, Docker sandbox. LLM providers behind one interface (Anthropic and OpenAI-compatible). Model IDs and keys come from env vars only. Temperature 0. Every LLM call is cached on disk. LLM_MODE = live | replay | mock.

Oracles: (A) crash, timeout or wrong type; (B) differential vs a hand-written reference solution at the same frozen time and tz; (C) named invariants; (D) metamorphic time-zone check (UTC, Asia/Kolkata, America/Los_Angeles, Pacific/Kiritimati) when tz_invariant is true; (E) static warnings for stale assumptions (hardcoded years, utcnow, naive/aware mixing). Warnings are not failures.

Sandbox: Docker, non-root, --network none, --read-only, --tmpfs /tmp, --memory 256m, --cpus 0.5, --pids-limit 64, --cap-drop ALL, no-new-privileges, 20s timeout. If Docker is unavailable, refuse to run untrusted code unless ALLOW_UNSAFE_SUBPROCESS=1.

Safeguards: secret scrubber before any text reaches a model; human approval of rules and fixes; append-only JSONL audit log.

Honesty rules: NEVER fabricate numbers or results. Every number in docs must come from a real run. State limitations plainly: Python only; clean result means no failure found, not a safety guarantee.

Working rules for every session:
1. Read AGENTS.md and STATUS.md first.
2. Work on ONLY the phase you were given. Do not start the next phase.
3. Make small commits (one logical change each) using Conventional Commits (feat:, test:, fix:, docs:, chore:, refactor:).
4. Run `make check` (ruff + pytest) before every commit. Never commit failing tests or lint errors. Never commit .env or secrets.
5. At the end of the phase: tick the box in STATUS.md, note decisions or open problems in DECISIONS.md, commit, tag it (phase-N), print `git log --oneline` for the phase, and STOP.
6. If something is ambiguous, pick the simplest option, record it in DECISIONS.md, and continue.
