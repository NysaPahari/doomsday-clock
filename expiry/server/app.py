"""FastAPI server for Expiry Date (doomsday-clock)."""

from __future__ import annotations

import datetime as dt
import difflib
import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from expiry import __version__
from expiry.analyzer import (
    AnalysisProposal,
    ApprovalRequiredError,
    approve_proposal,
    propose_analysis,
    require_approved,
)
from expiry.bench import DEFAULT_RESULTS_DIR
from expiry.demo import DEMO_CODE, DEMO_FIXED_CODE, DEMO_MODEL_SPEC, get_demo_payload
from expiry.explainer import explain_failure, template_explanation
from expiry.fixer import FixApprovalRequiredError, FixProposal, apply_fix, approve_fix, propose_fix
from expiry.llm import (
    DiskLLMCache,
    LLMCacheMissError,
    LLMConfigurationError,
    LLMMode,
    build_provider,
    get_helper_model,
    get_llm_mode,
)
from expiry.oracles import (
    INVARIANT_REGISTRY,
    OracleFinding,
    OracleReport,
    check_oracle_a,
    check_oracle_c,
    check_oracle_d,
    check_oracle_e,
)
from expiry.runner import DateScanResult, scan_earliest_failure
from expiry.safety import AuditLogger, scrub_secrets
from expiry.sandbox import DockerSandboxRunner, SandboxRequest
from expiry.shrinker import DEFAULT_REPORTS_DIR, ReplayCase, ReplayReport, save_replay_report
from expiry.tasks.schema import InvariantSpec, TaskCase, TaskSpec

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
DEFAULT_FEEDBACK_PATH = Path("feedback.jsonl")
DEFAULT_DEMO_VIDEO_PATH = Path("submission_assets") / "Expiry_Date_Demo_Video.mp4"


class AnalyzeRequest(BaseModel):
    code: str = Field(min_length=1)
    description: str = ""
    entrypoint: str | None = None
    model: str | None = None


class ApproveProposalRequest(BaseModel):
    invariants: list[InvariantSpec] = Field(default_factory=list)
    risky_dates: list[str] = Field(default_factory=list)
    args: list[Any] = Field(default_factory=list)
    kwargs: dict[str, Any] = Field(default_factory=dict)
    tz_invariant: bool = True
    approved_by: str = "human"


class SuggestFixRequest(BaseModel):
    model: str | None = None


class ApproveFixRequest(BaseModel):
    approved_by: str = "human"


class FeedbackRequest(BaseModel):
    report_id: str | None = None
    verdict_status: str | None = None
    reason: str = Field(min_length=1)
    expected_behavior: str = ""


class FeedbackResponse(BaseModel):
    saved: bool
    feedback_id: str
    path: str


class FailureCard(BaseModel):
    case_id: str
    oracle: str
    frozen_time: str | None = None
    tz: str = "UTC"
    message: str
    impact: str
    replay_command: str


class TrustSummary(BaseModel):
    """Explicit breakdown of what was tested, excluded, AI-assisted, and code-measured."""

    what_was_tested: list[str] = Field(default_factory=list)
    what_was_not_tested: list[str] = Field(default_factory=list)
    where_ai_was_involved: list[str] = Field(default_factory=list)
    what_was_measured_by_code: list[str] = Field(default_factory=list)


CONFIDENCE_LABELS: dict[str, str] = {
    "failure_proven": "Failure proven (replay it yourself)",
    "warning": "Warning (stale-assumption pattern, not proven)",
    "no_failure_found": "No failure found (not a safety guarantee)",
    "inconclusive": "Inconclusive",
}


class RunResponse(BaseModel):
    report_id: str
    proposal_id: str
    passed: bool
    verdict_status: str = "no_failure_found"
    confidence_label: str = CONFIDENCE_LABELS["no_failure_found"]
    scan: DateScanResult
    failures: list[FailureCard] = Field(default_factory=list)
    warnings: list[OracleFinding] = Field(default_factory=list)
    timeline: dict[str, Any]
    trust: TrustSummary = Field(default_factory=TrustSummary)
    response_source: str = "recorded"


class FixResponse(BaseModel):
    fix_id: str
    report_id: str
    original_code: str
    proposed_code: str
    diff: str
    passed_original: bool
    passed_held_out: bool
    repair_succeeded: bool
    before_passed: bool
    after_passed: bool
    approved: bool = False
    approved_by: str | None = None
    approved_at: str | None = None
    response_source: str = "recorded"


def _build_synthetic_task(proposal: AnalysisProposal, description: str) -> TaskSpec:
    dates = proposal.risky_dates or ["2028-02-29T12:00:00+00:00"]
    cases = [
        TaskCase(
            name=f"case_{i + 1}",
            args=list(proposal.args),
            kwargs=dict(proposal.kwargs),
            frozen_time=ts,
            tz="UTC",
        )
        for i, ts in enumerate(dates)
    ]
    return TaskSpec(
        id=f"user_{proposal.entrypoint}",
        title=f"User check: {proposal.entrypoint}",
        prompt=description or f"Fix function `{proposal.entrypoint}` so all invariants pass.",
        entrypoint=proposal.entrypoint,
        reference_solution=proposal.code,
        naive_solution=proposal.code,
        tz_invariant=proposal.tz_invariant,
        cases=cases,
        invariants=proposal.invariants,
    )


def _run_user_invariants_only(
    task: TaskSpec,
    code: str,
    sandbox: DockerSandboxRunner,
) -> OracleReport:
    """Evaluate user-submitted code with Oracles A, C, D, and E (no reference solution)."""
    findings: list[OracleFinding] = []
    warnings = check_oracle_e(code)
    for case in task.cases:
        res = sandbox.run(
            SandboxRequest(
                code=code,
                func_name=task.entrypoint,
                args=case.args,
                kwargs=case.kwargs,
                frozen_time=case.frozen_time,
                tz=case.tz,
            )
        )
        findings.append(check_oracle_a(res, case.expected_type or task.expected_type, case))
        if task.invariants:
            findings.extend(check_oracle_c(res, task.invariants, case))
    if task.tz_invariant and task.cases:
        findings.append(check_oracle_d(code, task.entrypoint, task.cases[0], sandbox))

    hard_failures = [f for f in findings if not f.is_warning and not f.passed]
    dated = [f for f in hard_failures if f.frozen_time]
    earliest = (
        min(dated, key=lambda f: f.frozen_time or "")
        if dated
        else (hard_failures[0] if hard_failures else None)
    )
    return OracleReport(
        task_id=task.id,
        passed=len(hard_failures) == 0,
        findings=findings,
        warnings=warnings,
        earliest_failure=earliest,
    )


def _resolve_model_spec(mode: LLMMode, requested_model: str | None = None) -> str:
    """Resolve the model spec for web API calls based on execution mode."""
    if requested_model:
        return requested_model
    if mode == "live":
        return get_helper_model()
    return DEMO_MODEL_SPEC


def create_app(
    *,
    results_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
    cache_dir: str | Path | None = None,
    audit_log_path: str | Path | None = None,
    feedback_log_path: str | Path | None = None,
    demo_video_path: str | Path | None = None,
    llm_mode: LLMMode | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
) -> FastAPI:
    """Create and configure the Expiry Date FastAPI application."""
    app = FastAPI(
        title="Expiry Date",
        description="The Doomsday Clock for AI-written code.",
        version=__version__,
    )

    resolved_results_dir = Path(results_dir) if results_dir is not None else DEFAULT_RESULTS_DIR
    resolved_reports_dir = Path(reports_dir) if reports_dir is not None else DEFAULT_REPORTS_DIR
    resolved_feedback_path = (
        Path(feedback_log_path) if feedback_log_path is not None else DEFAULT_FEEDBACK_PATH
    )
    resolved_demo_video_path = (
        Path(demo_video_path) if demo_video_path is not None else DEFAULT_DEMO_VIDEO_PATH
    )
    disk_cache = DiskLLMCache(cache_dir=cache_dir)
    audit = AuditLogger(log_path=audit_log_path)
    sandbox = sandbox_runner or DockerSandboxRunner()

    proposals: dict[str, AnalysisProposal] = {}
    descriptions: dict[str, str] = {}
    run_records: dict[str, dict[str, Any]] = {}
    fix_proposals: dict[str, tuple[FixProposal, str, bool]] = {}

    if WEB_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index_page() -> Any:
        index_file = WEB_DIR / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        return HTMLResponse("<h1>Expiry Date</h1><p>Frontend assets not found.</p>")

    @app.get("/results", response_class=HTMLResponse)
    def results_page() -> Any:
        res_file = WEB_DIR / "results.html"
        if res_file.is_file():
            return FileResponse(res_file)
        return HTMLResponse("<h1>Expiry Date Results</h1><p>Results page not found.</p>")

    @app.get("/api/demo-video")
    def demo_video_file() -> Any:
        if resolved_demo_video_path.is_file():
            return FileResponse(
                resolved_demo_video_path,
                media_type="video/mp4",
                filename=resolved_demo_video_path.name,
            )
        raise HTTPException(status_code=404, detail="Recorded demo video not found locally.")

    @app.get("/demo-video", response_class=HTMLResponse)
    def demo_video_page() -> HTMLResponse:
        if resolved_demo_video_path.is_file():
            body = (
                "<p class='hint'>This walkthrough replays pre-recorded responses from "
                "<code>demo_cache/</code> (no API key or network required).</p>"
                "<div style='margin-top:1rem;'>"
                "<video controls preload='metadata' "
                "style='width:100%;max-height:74vh;border-radius:8px;background:#0f172a;' "
                "src='/api/demo-video' aria-label='Expiry Date recorded demo walkthrough video'>"
                "Your browser does not support HTML5 video playback."
                "</video></div>"
            )
        else:
            body = (
                "<div class='status-banner' role='status'>"
                "&#9888; Recorded demo video is not present locally. "
                "See <code>RUNNING.md</code> for instructions to run the offline demo."
                "</div>"
            )
        return HTMLResponse(
            "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8' />"
            "<meta name='viewport' content='width=device-width, initial-scale=1.0' />"
            "<title>Recorded Demo Video — Expiry Date</title>"
            "<link rel='stylesheet' href='/static/styles.css?v=5' /></head><body>"
            "<a class='skip-link' href='#main-content'>Skip to main content</a>"
            "<header class='site-header' role='banner'><div class='container header-inner'>"
            "<div><h1 class='brand-title'>Expiry Date</h1>"
            "<p class='brand-tagline'>The Doomsday Clock for AI-written code</p></div>"
            "<nav aria-label='Primary navigation'><ul class='nav-list'>"
            "<li><a href='/'>&larr; Back to Analyzer</a></li>"
            "<li><a href='/results'>Benchmark Results</a></li>"
            "</ul></nav></div></header>"
            "<main id='main-content' class='container' tabindex='-1'>"
            "<section class='card'><h2>Recorded Demo Walkthrough</h2>"
            f"{body}</section></main></body></html>"
        )

    @app.post("/api/feedback", response_model=FeedbackResponse)
    def report_wrong_result(req: FeedbackRequest) -> FeedbackResponse:
        feedback_id = uuid.uuid4().hex[:12]
        entry = {
            "timestamp": dt.datetime.now(dt.UTC).isoformat(),
            "feedback_id": feedback_id,
            "report_id": req.report_id,
            "verdict_status": req.verdict_status,
            "reason": scrub_secrets(req.reason.strip()),
            "expected_behavior": scrub_secrets(req.expected_behavior.strip()),
        }
        resolved_feedback_path.parent.mkdir(parents=True, exist_ok=True)
        with resolved_feedback_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
        audit.record(
            "wrong_result_reported",
            actor="human",
            details={
                "feedback_id": feedback_id,
                "report_id": req.report_id,
                "verdict_status": req.verdict_status,
            },
        )
        return FeedbackResponse(
            saved=True,
            feedback_id=feedback_id,
            path=str(resolved_feedback_path),
        )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        mode = get_llm_mode(llm_mode)
        source = "recorded" if mode == "replay" else ("live" if mode == "live" else "mock")
        return {
            "status": "ok",
            "version": __version__,
            "llm_mode": mode,
            "response_source": source,
            "default_model": _resolve_model_spec(mode),
            "invariants": sorted(INVARIANT_REGISTRY),
        }

    @app.get("/api/demo")
    def demo_example() -> dict[str, Any]:
        return get_demo_payload()

    @app.post("/api/analyze", response_model=AnalysisProposal)
    def analyze_code(req: AnalyzeRequest) -> AnalysisProposal:
        mode = get_llm_mode(llm_mode)
        normalized_code = req.code.replace("\r\n", "\n")
        if normalized_code.strip() == DEMO_CODE.strip():
            normalized_code = DEMO_CODE
        elif normalized_code.strip() == DEMO_FIXED_CODE.strip():
            normalized_code = DEMO_FIXED_CODE
        try:
            provider = build_provider(_resolve_model_spec(mode, req.model))
            proposal = propose_analysis(
                normalized_code,
                entrypoint=req.entrypoint,
                provider=provider,
                mode=mode,
                cache=disk_cache,
                audit_logger=audit,
            )
        except (LLMCacheMissError, LLMConfigurationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        proposals[proposal.proposal_id] = proposal
        descriptions[proposal.proposal_id] = req.description
        return proposal

    @app.post("/api/proposals/{proposal_id}/approve", response_model=AnalysisProposal)
    def approve_rules(proposal_id: str, req: ApproveProposalRequest) -> AnalysisProposal:
        existing = proposals.get(proposal_id)
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Proposal {proposal_id!r} not found")
        approved = approve_proposal(
            existing,
            approved_by=req.approved_by,
            invariants=req.invariants,
            risky_dates=req.risky_dates,
            args=req.args,
            kwargs=req.kwargs,
            tz_invariant=req.tz_invariant,
            audit_logger=audit,
        )
        proposals[proposal_id] = approved
        return approved

    @app.post("/api/proposals/{proposal_id}/run", response_model=RunResponse)
    def run_proposal(proposal_id: str) -> RunResponse:
        proposal = proposals.get(proposal_id)
        if proposal is None:
            raise HTTPException(status_code=404, detail=f"Proposal {proposal_id!r} not found")
        try:
            require_approved(proposal)
        except ApprovalRequiredError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        mode = get_llm_mode(llm_mode)
        provider = None
        try:
            provider = build_provider(_resolve_model_spec(mode))
        except (LLMCacheMissError, LLMConfigurationError):
            provider = None

        def _safe_explain(
            entrypoint: str,
            *,
            oracle: str | None,
            frozen_time: str | None,
            error_message: str | None,
            allowed_values: list[Any],
        ) -> str:
            if provider is None:
                return template_explanation(
                    entrypoint,
                    oracle=oracle,
                    frozen_time=frozen_time,
                    error_message=error_message,
                )
            try:
                return explain_failure(
                    entrypoint,
                    oracle=oracle,
                    frozen_time=frozen_time,
                    error_message=error_message,
                    allowed_values=allowed_values,
                    provider=provider,
                    mode=mode,
                    cache=disk_cache,
                )
            except (LLMCacheMissError, LLMConfigurationError):
                return template_explanation(
                    entrypoint,
                    oracle=oracle,
                    frozen_time=frozen_time,
                    error_message=error_message,
                )

        description = descriptions.get(proposal_id, "")
        task = _build_synthetic_task(proposal, description)

        scan = scan_earliest_failure(
            proposal.code,
            proposal.entrypoint,
            args=proposal.args,
            kwargs=proposal.kwargs,
            invariants=proposal.invariants,
            proposal=proposal,
            sandbox_runner=sandbox,
            audit_logger=audit,
        )
        oracle_report = _run_user_invariants_only(task, proposal.code, sandbox)

        report_id = uuid.uuid4().hex[:12]
        replay_cases: list[ReplayCase] = []
        failure_cards: list[FailureCard] = []
        markers: list[dict[str, Any]] = []

        if not scan.passed and scan.earliest_failing_date:
            cid = "scan-earliest"
            replay_cases.append(
                ReplayCase(
                    case_id=cid,
                    code=proposal.code,
                    entrypoint=proposal.entrypoint,
                    args=list(proposal.args),
                    kwargs=dict(proposal.kwargs),
                    frozen_time=scan.earliest_failing_date,
                    tz="UTC",
                    invariants=proposal.invariants,
                )
            )
            impact = _safe_explain(
                proposal.entrypoint,
                oracle=scan.failed_oracle,
                frozen_time=scan.earliest_failing_date,
                error_message=scan.reason,
                allowed_values=[proposal.code, *proposal.args, *proposal.kwargs.values()],
            )
            failure_cards.append(
                FailureCard(
                    case_id=cid,
                    oracle=scan.failed_oracle or "C",
                    frozen_time=scan.earliest_failing_date,
                    tz="UTC",
                    message=scan.reason,
                    impact=impact,
                    replay_command=f"python -m expiry replay {report_id} {cid}",
                )
            )
            markers.append(
                {
                    "case_id": cid,
                    "date": scan.earliest_failing_date,
                    "oracle": scan.failed_oracle or "C",
                    "message": scan.reason,
                }
            )

        hard_failures = [f for f in oracle_report.findings if not f.is_warning and not f.passed]
        for idx, finding in enumerate(hard_failures):
            cid = f"case-{idx + 1}"
            replay_cases.append(
                ReplayCase(
                    case_id=cid,
                    code=proposal.code,
                    entrypoint=proposal.entrypoint,
                    args=list(proposal.args),
                    kwargs=dict(proposal.kwargs),
                    frozen_time=finding.frozen_time,
                    tz=finding.tz or "UTC",
                    invariants=proposal.invariants,
                )
            )
            impact = _safe_explain(
                proposal.entrypoint,
                oracle=finding.oracle,
                frozen_time=finding.frozen_time,
                error_message=finding.message,
                allowed_values=[proposal.code, *proposal.args, *proposal.kwargs.values()],
            )
            failure_cards.append(
                FailureCard(
                    case_id=cid,
                    oracle=finding.oracle,
                    frozen_time=finding.frozen_time,
                    tz=finding.tz or "UTC",
                    message=finding.message,
                    impact=impact,
                    replay_command=f"python -m expiry replay {report_id} {cid}",
                )
            )
            if finding.frozen_time:
                markers.append(
                    {
                        "case_id": cid,
                        "date": finding.frozen_time,
                        "oracle": finding.oracle,
                        "message": finding.message,
                    }
                )

        if replay_cases:
            save_replay_report(
                ReplayReport(report_id=report_id, cases=replay_cases),
                reports_dir=resolved_reports_dir,
            )

        overall_passed = scan.passed and oracle_report.passed
        run_records[report_id] = {
            "proposal": proposal,
            "task": task,
            "report": oracle_report,
            "passed": overall_passed,
        }

        inv_names = [i.name for i in proposal.invariants] or ["baseline crash/timeout only"]
        tz_list = (
            "UTC, Asia/Kolkata, America/Los_Angeles, Pacific/Kiritimati"
            if proposal.tz_invariant
            else "UTC only"
        )
        trust = TrustSummary(
            what_was_tested=[
                f"Daily scan: 2027-01-01 to 2040-12-31 ({scan.dates_checked} dates checked)",
                f"Risky dates ({len(proposal.risky_dates)}): "
                + ", ".join(proposal.risky_dates[:5]),
                f"Time zones: {tz_list}",
                f"Approved rules: {', '.join(inv_names)}",
            ],
            what_was_not_tested=[
                "Languages other than Python 3.11+",
                "Network requests, databases, file I/O, or external services",
                "OS/C-extension clocks outside Python time-machine simulation",
                "Inputs beyond the approved arguments and keyword arguments",
            ],
            where_ai_was_involved=[
                "Rule and risky-date proposal (reviewed and approved by human before running)",
                "One-sentence plain-language impact explanation (checked against run data)",
                "Optional fix suggestion (retested in sandbox, never auto-applied)",
            ],
            what_was_measured_by_code=[
                "Sandbox crashes, exceptions, and timeouts (Oracle A)",
                "Approved invariant checks against actual return values (Oracle C)",
                "Time-zone metamorphic check across simulated time zones (Oracle D)",
                "Static stale-assumption warnings (Oracle E — informational only)",
            ],
        )

        if oracle_report.verdict == "inconclusive":
            verdict_status = "inconclusive"
        elif not overall_passed:
            verdict_status = "failure_proven"
        elif oracle_report.warnings:
            verdict_status = "warning"
        else:
            verdict_status = "no_failure_found"

        return RunResponse(
            report_id=report_id,
            proposal_id=proposal_id,
            passed=overall_passed,
            verdict_status=verdict_status,
            confidence_label=CONFIDENCE_LABELS[verdict_status],
            scan=scan,
            failures=failure_cards,
            warnings=oracle_report.warnings,
            timeline={
                "start": "2027-01-01",
                "end": "2040-12-31",
                "markers": markers,
            },
            trust=trust,
            response_source="recorded"
            if mode == "replay"
            else ("live" if mode == "live" else "mock"),
        )

    @app.post("/api/reports/{report_id}/fix", response_model=FixResponse)
    def suggest_fix(report_id: str, req: SuggestFixRequest | None = None) -> FixResponse:
        record = run_records.get(report_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Report {report_id!r} not found")

        proposal: AnalysisProposal = record["proposal"]
        task: TaskSpec = record["task"]
        initial_report: OracleReport = record["report"]
        before_passed: bool = record["passed"]

        mode = get_llm_mode(llm_mode)
        model_spec = _resolve_model_spec(mode, req.model if req and req.model else None)
        try:
            provider = build_provider(model_spec)
            fix_prop = propose_fix(
                task,
                proposal.code,
                initial_report,
                provider=provider,
                mode=mode,
                cache=disk_cache,
                sandbox_runner=sandbox,
                audit_logger=audit,
            )
        except (LLMCacheMissError, LLMConfigurationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Re-evaluate proposed code without comparing against the buggy user code as reference.
        after_original = _run_user_invariants_only(task, fix_prop.proposed_code, sandbox)
        held_out_task = task.model_copy(
            update={
                "id": f"{task.id}__held_out",
                "cases": [
                    TaskCase(
                        name="held_out_leap",
                        args=list(proposal.args),
                        kwargs=dict(proposal.kwargs),
                        frozen_time="2032-02-29T23:30:00+00:00",
                        tz="UTC",
                    ),
                    TaskCase(
                        name="held_out_y2038",
                        args=list(proposal.args),
                        kwargs=dict(proposal.kwargs),
                        frozen_time="2038-01-19T03:15:00+00:00",
                        tz="UTC",
                    ),
                ],
            }
        )
        after_held_out = _run_user_invariants_only(held_out_task, fix_prop.proposed_code, sandbox)
        updated_prop = fix_prop.model_copy(
            update={
                "original_report": after_original,
                "held_out_report": after_held_out,
                "passed_original": after_original.passed,
                "passed_held_out": after_held_out.passed,
                "repair_succeeded": after_original.passed and after_held_out.passed,
            }
        )

        diff_lines = list(
            difflib.unified_diff(
                proposal.code.splitlines(keepends=True),
                updated_prop.proposed_code.splitlines(keepends=True),
                fromfile="before.py",
                tofile="after.py",
            )
        )
        diff_text = "".join(diff_lines) or "# No code differences."

        fix_proposals[updated_prop.proposal_id] = (updated_prop, report_id, before_passed)
        return FixResponse(
            fix_id=updated_prop.proposal_id,
            report_id=report_id,
            original_code=updated_prop.original_code,
            proposed_code=updated_prop.proposed_code,
            diff=diff_text,
            passed_original=updated_prop.passed_original,
            passed_held_out=updated_prop.passed_held_out,
            repair_succeeded=updated_prop.repair_succeeded,
            before_passed=before_passed,
            after_passed=updated_prop.repair_succeeded,
            approved=False,
            response_source="recorded"
            if mode == "replay"
            else ("live" if mode == "live" else "mock"),
        )

    @app.post("/api/fixes/{fix_id}/approve", response_model=FixResponse)
    def approve_and_apply_fix(fix_id: str, req: ApproveFixRequest) -> FixResponse:
        entry = fix_proposals.get(fix_id)
        if entry is None:
            raise HTTPException(status_code=404, detail=f"Fix {fix_id!r} not found")
        fix_prop, report_id, before_passed = entry

        approved = approve_fix(fix_prop, approved_by=req.approved_by, audit_logger=audit)
        try:
            applied = apply_fix(approved, target_path=None, audit_logger=audit)
        except FixApprovalRequiredError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        fix_proposals[fix_id] = (approved, report_id, before_passed)
        diff_text = "".join(
            difflib.unified_diff(
                approved.original_code.splitlines(keepends=True),
                applied.splitlines(keepends=True),
                fromfile="before.py",
                tofile="after.py",
            )
        )
        return FixResponse(
            fix_id=approved.proposal_id,
            report_id=report_id,
            original_code=approved.original_code,
            proposed_code=applied,
            diff=diff_text or "# No code differences.",
            passed_original=approved.passed_original,
            passed_held_out=approved.passed_held_out,
            repair_succeeded=approved.repair_succeeded,
            before_passed=before_passed,
            after_passed=approved.repair_succeeded,
            approved=True,
            approved_by=approved.approved_by,
            approved_at=approved.approved_at,
        )

    @app.get("/api/results")
    def list_results() -> dict[str, Any]:
        runs: list[dict[str, Any]] = []
        if resolved_results_dir.is_dir():
            for run_dir in sorted(resolved_results_dir.iterdir(), reverse=True):
                summary_file = run_dir / "summary.json"
                if run_dir.is_dir() and summary_file.is_file():
                    try:
                        data = json.loads(summary_file.read_text(encoding="utf-8"))
                        runs.append(data)
                    except json.JSONDecodeError:
                        continue
        return {"runs": runs}

    @app.get("/api/results/{run_id}")
    def get_result(run_id: str) -> dict[str, Any]:
        run_dir = resolved_results_dir / run_id
        summary_file = run_dir / "summary.json"
        if not summary_file.is_file():
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")
        summary = json.loads(summary_file.read_text(encoding="utf-8"))
        md_file = run_dir / "summary.md"
        markdown = md_file.read_text(encoding="utf-8") if md_file.is_file() else ""
        return {"summary": summary, "markdown": markdown}

    return app
