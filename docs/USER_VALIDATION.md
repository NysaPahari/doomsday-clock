# User Validation Study — Session Template

> **Status:** TEMPLATE ONLY — No sessions have been run yet. Do not add findings or quotes until real user sessions are conducted.

## Target Users

- **Primary group:** University students and small engineering teams (1–10 developers) who use AI coding assistants to write Python functions involving dates, deadlines, renewals, schedules, or time zones, and who ship without dedicated QA or formal time-travel test suites.
- **Secondary group (Simple mode check):** Non-specialist builders (e.g., students or small-business owners using AI-generated scripts) who want a plain-language verdict without reading raw stack traces or diffs.

## Session Logistics

- **Duration:** 20–30 minutes per participant
- **Setup:** Local `make demo` (offline reproducible demo) or local web UI (`python -m expiry serve`), screen sharing / think-aloud protocol
- **Consent:** Confirm participant consent before taking notes; store no personal identifiers in the repository (use anonymous IDs `P1`, `P2`, ...).

---

## Part 1: Five Pre-Task Interview Questions

1. When you use an AI assistant to write Python code that handles dates, billing cycles, deadlines, or time zones, how do you currently check whether it will still work next year or on leap days / DST changes?
2. Have you ever encountered a date or time-zone bug after deploying AI-written or hand-written code? If so, how was it discovered?
3. When a tool tells you "no bugs found", what level of confidence do you assume, and what information would you want to see to trust (or question) that verdict?
4. Would you let an AI tool automatically apply a suggested code fix, or do you prefer reviewing and approving a diff first? Why?
5. In a PR check or local web tool, what would make a date-bug report immediately actionable versus noisy or easy to ignore?

---

## Part 2: Three-Task Usability Script

Ask the participant to think aloud. Do not guide them unless they are stuck for more than 60 seconds (note any assistance given).

### Task 1: Discover the Earliest Failing Date (Demo Flow)
- **Prompt to participant:** *"Load the built-in `add_months` demo, review the proposed rules, approve them, and run the 2027–2040 scan. Tell me the earliest date the code breaks and explain in your own words what goes wrong."*
- **Success criteria:** Participant completes Analyze → Approve Rules → Run Scan, identifies the earliest failing date, and reads the plain-language impact + confidence label (*"Failure proven (replay it yourself)"*).
- **Observe:** Did they understand why rules require approval before execution? Did they notice the Trust Panel and the Recorded/Live badge?

### Task 2: Evaluate Simple Mode & Verify a Suggested Fix
- **Prompt to participant:** *"Switch to Simple mode and tell me what changed. Then ask the tool to suggest a fix, check whether the fix passed both original and held-out dates, and decide whether to approve it."*
- **Success criteria:** Participant toggles Simple/Advanced mode, triggers Suggest Fix, inspects the before/after comparison, and explicitly clicks Approve & Apply Fix (or declines with a reason).
- **Observe:** Is Simple mode clear to a non-specialist? Does the participant understand what "held-out dates" means?

### Task 3: Interpret Scope Limits & Report a Wrong Result
- **Prompt to participant:** *"Look at the Trust & Verification Breakdown on the result page and tell me two things the tool did NOT test. Then suppose you disagreed with an explanation—show me how you would report it."*
- **Success criteria:** Participant locates *"What was NOT tested"* in the Trust Panel and submits feedback via the **"Report a wrong result"** button.
- **Observe:** Do participants accurately distinguish between *"No failure found (not a safety guarantee)"* and *"Failure proven"*?

---

## Part 3: Results Table (Empty — Fill After Real Sessions)

| Participant ID | Role (Student / Small Team / Non-Dev) | Task 1 Completed (Y/N) | Task 1 Time (s) | Task 2 Completed (Y/N) | Task 2 Time (s) | Task 3 Completed (Y/N) | Task 3 Time (s) | Confused by Approval Gate? (Y/N) | Preferred Mode (Simple / Advanced) | Key Observations / Verbatim Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P1 | | | | | | | | | | |
| P2 | | | | | | | | | | |
| P3 | | | | | | | | | | |
| P4 | | | | | | | | | | |
| P5 | | | | | | | | | | |

## Summary of Findings (Leave Blank Until Sessions Are Complete)

- **What worked well:** _[Pending real user sessions]_
- **Top usability issues to fix:** _[Pending real user sessions]_
- **Changes made after validation:** _[Pending real user sessions]_
