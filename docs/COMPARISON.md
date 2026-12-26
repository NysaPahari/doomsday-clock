# How Expiry Date (Doomsday Clock) Compares to Existing Tools

Expiry Date does not replace linters, property-based testing frameworks, or clock-mocking libraries—in fact, it builds on top of `ruff` and `time-machine`. Its value is combining five pieces into a single execution-backed workflow tailored to date and time-zone bugs in AI-written Python code:

1. **Optional LLM-proposed rules and risky dates** (with human approval, or skipped entirely in `--no-llm` mode),
2. **Execution-based verdicts** inside a hardened Docker sandbox (never an LLM judging code),
3. **Earliest-failure countdown** via a 2027–2040 daily scan,
4. **Minimal shrunken replay** (`python -m expiry replay <report_id> <case_id>`), and
5. **Fix-and-retest** on both original cases and held-out dates the fixer never saw.

Below is a fair comparison with four adjacent tool categories, stating what each category does better.

---

## Side-by-Side Overview

| Category (Examples) | How It Works | What It Does Better Than Expiry Date | Where Expiry Date Complements It |
| --- | --- | --- | --- |
| **Linters & Static Analysers** (`ruff`, `flake8`, `mypy`, `pylint`, `bandit`) | Parses source code / AST / types without executing it. | Instant feedback (milliseconds), works across entire codebases without needing runnable entrypoints, catches broad style/type/security issues and deprecated APIs like `datetime.utcnow()` (e.g., Ruff `DTZ` rules). | Static rules cannot prove runtime logic bugs such as `date(y, m + 1, 31)` crashing on leap days or DST arithmetic drifting by 1 hour. Expiry Date treats static checks as non-failing warnings (Oracle E) and relies on executing code for verdicts. |
| **Property-Based Testing** (`Hypothesis`) | Generates diverse random inputs from user-defined strategies and shrinks failing examples to a minimal counterexample. | Far more general: tests arbitrary data structures, stateful systems, and complex domain properties written by engineers; mature shrinking engine and pytest integration. | Requires the developer to write the test harness, strategies, clock-freezing glue, and properties by hand. Expiry Date ships ready-made calendar/timezone oracles (Oracles A–D), a fixed calendar of risky instants, a 2027–2040 scan, and an optional fix-and-retest loop. |
| **Clock-Mocking Libraries** (`time-machine`, `freezegun`) | Intercepts Python (and in `time-machine`'s case, C-level CPython/lib-level `[VERIFY]`) time calls inside a test process so `datetime.now()` / `time.time()` return a frozen or shifted instant. | Lightweight, composable building blocks that fit directly into any existing `pytest` or `unittest` suite and work with real application code, databases, and frameworks. | They only move the clock—they do not choose which future dates or time zones to test, do not isolate untrusted AI-written code in a container, do not define oracles, and do not propose or verify fixes. Expiry Date uses `time-machine` inside its Docker sandbox. |
| **LLM Code Reviewers** (chatbots, PR review bots) | Sends code diffs to an LLM and asks it to point out bugs or suggest edits in natural language. | Broad language support (not limited to Python), can review architecture, readability, naming, and code that depends on external APIs or databases without running it. | LLM reviewers guess whether code works without executing it, leading to both false alarms and missed edge cases. Expiry Date never trusts an LLM verdict: every reported failure is proven by running the code and includes a replayable command. |

---

## Category Details

### 1. Linters and Static Analysers
Tools like **Ruff** (including its `flake8-datetimez` / `DTZ` rule set) and **mypy** analyse Python code without running it. They are fast, deterministic, and catch missing timezone arguments, deprecated `datetime.utcnow()`, and type mismatches across whole repositories.
- **What they do better:** Broad repository-wide coverage in milliseconds, zero sandbox overhead, and no need to construct sample function arguments.
- **How Expiry Date differs:** Expiry Date includes a small static pass (Oracle E) purely as informational *warnings* (*"Warning (stale-assumption pattern, not proven)"*), while actual pass/fail verdicts require executing the function across simulated dates and time zones.

### 2. Property-Based Testing Libraries (e.g., Hypothesis)
**Hypothesis** lets Python developers specify input strategies (including `hypothesis.strategies.datetimes()` and `timezones()`) and invariants, automatically searching for counterexamples and shrinking them to a minimal failing input.
- **What it does better:** General-purpose testing for any Python domain (parsers, serializers, state machines, numerical algorithms), battle-tested shrinking, and seamless integration into existing test suites.
- **How Expiry Date differs:** Hypothesis requires a human to author the test, strategies, and clock-freezing setup. Expiry Date focuses specifically on calendar/time-zone fragility in AI-generated snippets: it combines deterministic risky instants + a 2027–2040 daily scan, optional LLM-proposed invariants (gated by human approval), an earliest-failure countdown, a CLI replay command, and sandbox-verified repair.

### 3. Clock-Mocking Libraries (e.g., `time-machine`, `freezegun`)
**`time-machine`** and **`freezegun`** let tests travel to a specific timestamp. `time-machine` patches C-level clock functions in CPython (and supports `time.tzset()` on POSIX), while `freezegun` patches Python's `datetime` and `time` modules `[VERIFY exact C-extension coverage differences across versions]`.
- **What they do better:** Direct, low-overhead use inside any existing application test suite (Django, FastAPI, SQLAlchemy, etc.) without containerizing a single function.
- **How Expiry Date differs:** Expiry Date wraps `time-machine` inside a locked-down Docker container (`--network none`, `--read-only`, non-root, resource caps), drives it across fixed risky instants and four time zones (`UTC`, `Asia/Kolkata`, `America/Los_Angeles`, `Pacific/Kiritimati`), and turns failures into an earliest-failure date, minimal replay, and tested patch.

### 4. LLM Code Reviewers
General LLM code reviewers read a pull request and comment on potential bugs or style issues.
- **What they do better:** Support every programming language, understand multi-file business context, and can comment on code that relies on databases, third-party APIs, or UI frameworks.
- **How Expiry Date differs:** Expiry Date restricts the LLM to non-authoritative roles (proposing rules/dates for human approval, grounded one-sentence explanations, and candidate patches) while grounding every verdict and every repair check in actual sandbox execution.

---

## Limitations of Expiry Date
- **Python only** (Python 3.11+ self-contained functions).
- **Simulated Python clock only:** cannot test external databases, network services, or non-Python processes.
- **Clean != proven safe:** *"No failure found (not a safety guarantee)"* means no bug triggered under the tested dates, time zones, and approved rules.
