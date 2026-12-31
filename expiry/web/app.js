/* Expiry Date vanilla frontend (input & rule approval) */
(() => {
  const state = {
    strings: {},
    simpleMode: false,
    availableInvariants: [],
    proposal: null,
    runData: null,
    fixData: null,
  };

  function t(key, fallback) {
    return (state.strings && state.strings[key]) || fallback;
  }

  const els = {
    banner: document.getElementById("status-banner"),
    modeSourceBadge: document.getElementById("mode-source-badge"),
    viewModeToggle: document.getElementById("view-mode-toggle"),
    loadDemoBtn: document.getElementById("load-demo-btn"),
    analyzeForm: document.getElementById("analyze-form"),
    descriptionInput: document.getElementById("description-input"),
    codeInput: document.getElementById("code-input"),
    analyzeBtn: document.getElementById("analyze-btn"),
    approvalSection: document.getElementById("approval-section"),
    approvalBadge: document.getElementById("approval-badge"),
    entrypointDisplay: document.getElementById("entrypoint-display"),
    argsInput: document.getElementById("args-input"),
    invariantsList: document.getElementById("invariants-list"),
    riskyDatesInput: document.getElementById("risky-dates-input"),
    tzInvariantInput: document.getElementById("tz-invariant-input"),
    approveRulesBtn: document.getElementById("approve-rules-btn"),
    runScanBtn: document.getElementById("run-scan-btn"),
    resultsSection: document.getElementById("results-section"),
    runStatusBadge: document.getElementById("run-status-badge"),
    simpleClockCard: document.getElementById("simple-clock-card"),
    timelineContainer: document.getElementById("timeline-container"),
    failuresContainer: document.getElementById("failures-container"),
    warningsContainer: document.getElementById("warnings-container"),
    trustPanel: document.getElementById("trust-panel"),
    suggestFixBtn: document.getElementById("suggest-fix-btn"),
    reportWrongBtn: document.getElementById("report-wrong-btn"),
    feedbackPanel: document.getElementById("feedback-panel"),
    feedbackReason: document.getElementById("feedback-reason"),
    submitFeedbackBtn: document.getElementById("submit-feedback-btn"),
    cancelFeedbackBtn: document.getElementById("cancel-feedback-btn"),
    fixSection: document.getElementById("fix-section"),
    fixStatusBadge: document.getElementById("fix-status-badge"),
    fixComparison: document.getElementById("fix-comparison"),
    fixDiff: document.getElementById("fix-diff"),
    approveFixBtn: document.getElementById("approve-fix-btn"),
    guidePopup: document.getElementById("guide-popup"),
    guideStepPill: document.getElementById("guide-step-pill"),
    guideTitle: document.getElementById("guide-title"),
    guideMessage: document.getElementById("guide-message"),
    guideBody: document.getElementById("guide-body"),
    guideToggleBtn: document.getElementById("guide-toggle-btn"),
    guideActionBtn: document.getElementById("guide-action-btn"),
  };

  let guideTargetEl = null;

  function setGuideCollapsed(collapsed) {
    if (!els.guidePopup || !els.guideToggleBtn) return;
    els.guidePopup.classList.toggle("collapsed", Boolean(collapsed));
    els.guideToggleBtn.setAttribute("aria-expanded", String(!collapsed));
    els.guideToggleBtn.setAttribute(
      "aria-label",
      collapsed
        ? t("guideExpand", "Expand next step guide")
        : t("guideMinimize", "Minimize next step guide")
    );
    els.guideToggleBtn.textContent = collapsed ? "+" : "−";
  }

  function updateGuide(stage) {
    if (!els.guidePopup || !els.guideStepPill || !els.guideTitle || !els.guideMessage) return;
    const hasCode = Boolean(els.codeInput && els.codeInput.value.trim());
    const config = {
      start: {
        step: "Step 1 of 6",
        title: t("guideStep1Title", "Load or paste code"),
        msg: hasCode
          ? t(
              "guideStep1AnalyzeMsg",
              "Code ready! Click Analyze Code to propose rules without executing code yet."
            )
          : t(
              "guideStep1Msg",
              "Paste Python code or click Load Buggy Demo (add_months), then click Analyze Code."
            ),
        action: hasCode
          ? t("guideStep1AnalyzeAction", "Analyze Code")
          : t("guideStep1Action", "Load Buggy Demo"),
        target: hasCode ? els.analyzeBtn : els.loadDemoBtn,
      },
      demo_loaded: {
        step: "Step 1 of 6",
        title: t("guideStep1Title", "Load or paste code"),
        msg: t(
          "guideStep1AnalyzeMsg",
          "Demo code loaded! Click Analyze Code to propose rules without executing code yet."
        ),
        action: t("guideStep1AnalyzeAction", "Analyze Code"),
        target: els.analyzeBtn,
      },
      approve_rules: {
        step: "Step 2 of 6",
        title: t("guideStep2Title", "Approve rules"),
        msg: t(
          "guideStep2Msg",
          "Review the proposed invariants, arguments, and risky dates, then click Approve Rules."
        ),
        action: t("guideStep2Action", "Go to Approve Rules"),
        target: els.approveRulesBtn,
      },
      run_scan: {
        step: "Step 3 of 6",
        title: t("guideStep3Title", "Run 2027–2040 scan"),
        msg: t(
          "guideStep3Msg",
          "Rules approved! Click Run 2027–2040 Scan to execute your code in the sandbox."
        ),
        action: t("guideStep3Action", "Go to Run Scan"),
        target: els.runScanBtn,
      },
      failures_found: {
        step: "Step 4 of 6",
        title: t("guideStep4FailTitle", "Review failures & fix"),
        msg: t(
          "guideStep4FailMsg",
          "Failures proven! Inspect the failure cards (or click Copy Replay to run in a second terminal), then click Suggest Fix."
        ),
        action: t("guideStep4FailAction", "Go to Suggest Fix"),
        target: els.suggestFixBtn,
      },
      clean_result: {
        step: "Step 4 of 6",
        title: t("guideStep4CleanTitle", "Review clean verdict"),
        msg: t(
          "guideStep4CleanMsg",
          "No failures found! Review the Trust Panel, paste new code (in Live mode), or click Load Buggy Demo to test again."
        ),
        action: t("guideStep4CleanAction", "View Trust Panel"),
        target: els.trustPanel,
      },
      replay_copied: {
        step: "Step 4 of 6",
        title: t("guideStep4FailTitle", "Review failures & fix"),
        msg: t(
          "guideReplayCopiedMsg",
          "Replay command copied! Open a second terminal tab, activate .venv, and paste it — or click Suggest Fix next."
        ),
        action: t("guideStep4FailAction", "Go to Suggest Fix"),
        target: els.suggestFixBtn,
      },
      approve_fix: {
        step: "Step 5 of 6",
        title: t("guideStep5Title", "Review & approve fix"),
        msg: t(
          "guideStep5Msg",
          "Review the diff and held-out retest result, then click Approve & Apply Fix."
        ),
        action: t("guideStep5Action", "Go to Approve Fix"),
        target: els.approveFixBtn,
      },
      fix_applied: {
        step: "Step 6 of 6",
        title: t("guideStep6Title", "Re-verify fixed code"),
        msg: t(
          "guideStep6Msg",
          "Fix applied to the editor! Click Analyze Code again to re-verify the fixed code, or open Benchmark Results."
        ),
        action: t("guideStep6Action", "Re-analyze Code"),
        target: els.analyzeBtn,
      },
    };
    const next = config[stage] || config.start;
    els.guideStepPill.textContent = next.step;
    els.guideTitle.textContent = next.title;
    els.guideMessage.textContent = next.msg;
    guideTargetEl = next.target || null;
    if (els.guideActionBtn) {
      els.guideActionBtn.textContent = next.action;
      els.guideActionBtn.hidden = !guideTargetEl;
    }
  }

  function setBanner(icon, message) {
    els.banner.hidden = false;
    els.banner.textContent = `${icon} ${message}`;
  }

  function setBadge(el, kind, icon, text) {
    el.className = `badge badge-${kind}`;
    el.innerHTML = `<span aria-hidden="true">${icon}</span> ${text}`;
  }

  function updateResponseSourceBadge(source) {
    if (!els.modeSourceBadge) return;
    if (source === "live") {
      els.modeSourceBadge.removeAttribute("href");
      els.modeSourceBadge.removeAttribute("target");
      els.modeSourceBadge.removeAttribute("rel");
      els.modeSourceBadge.removeAttribute("title");
      setBadge(els.modeSourceBadge, "pass", "&#9679;", "Live");
    } else if (source === "recorded") {
      els.modeSourceBadge.setAttribute("href", "/demo-video");
      els.modeSourceBadge.setAttribute("target", "_blank");
      els.modeSourceBadge.setAttribute("rel", "noopener noreferrer");
      els.modeSourceBadge.setAttribute("title", "Watch the recorded walkthrough video");
      setBadge(els.modeSourceBadge, "warn", "&#128252;", "Recorded demo");
      els.modeSourceBadge.classList.add("badge-link");
    } else {
      els.modeSourceBadge.removeAttribute("href");
      els.modeSourceBadge.removeAttribute("target");
      els.modeSourceBadge.removeAttribute("rel");
      els.modeSourceBadge.removeAttribute("title");
      setBadge(els.modeSourceBadge, "pending", "&#9881;", "Mock mode");
    }
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `Request failed (${resp.status})`);
    }
    return data;
  }

  function renderInvariantCheckboxes(selectedNames) {
    const selected = new Set(selectedNames);
    els.invariantsList.innerHTML = "";
    state.availableInvariants.forEach((name) => {
      const id = `inv-${name}`;
      const wrap = document.createElement("label");
      wrap.className = "checkbox-inline";
      wrap.setAttribute("for", id);

      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.id = id;
      cb.value = name;
      cb.checked = selected.has(name);

      const span = document.createElement("span");
      span.textContent = name;

      wrap.append(cb, span);
      els.invariantsList.appendChild(wrap);
    });
  }

  function populateApprovalPanel(proposal) {
    state.proposal = proposal;
    els.approvalSection.hidden = false;
    els.entrypointDisplay.value = proposal.entrypoint;
    els.argsInput.value = JSON.stringify(proposal.args || []);
    els.riskyDatesInput.value = (proposal.risky_dates || []).join("\n");
    els.tzInvariantInput.checked = Boolean(proposal.tz_invariant);
    renderInvariantCheckboxes((proposal.invariants || []).map((i) => i.name));

    if (proposal.approved) {
      setBadge(els.approvalBadge, "pass", "&#10003;", "Approved");
      els.runScanBtn.disabled = false;
    } else {
      setBadge(els.approvalBadge, "pending", "&#128274;", "Awaiting Approval");
      els.runScanBtn.disabled = true;
    }
  }

  async function loadDemo() {
    try {
      const demo = await apiJson("/api/demo");
      els.descriptionInput.value = demo.description;
      els.codeInput.value = demo.code;
      setBanner("✓", "Loaded built-in demo: buggy add_months. Click Analyze Code to begin.");
      updateGuide("demo_loaded");
    } catch (err) {
      setBanner("✗", `Could not load demo: ${err.message}`);
    }
  }

  async function handleAnalyze(event) {
    event.preventDefault();
    const rawCode = els.codeInput.value;
    if (!rawCode.trim()) {
      setBanner("⚠", "Please paste Python code before analyzing.");
      els.codeInput.focus();
      return;
    }
    els.analyzeBtn.disabled = true;
    els.analyzeBtn.setAttribute("aria-busy", "true");
    setBanner("⏳", "Analyzing code and proposing rules (no code executed yet)...");
    try {
      const proposal = await apiJson("/api/analyze", {
        method: "POST",
        body: JSON.stringify({
          code: rawCode,
          description: els.descriptionInput.value.trim(),
        }),
      });
      populateApprovalPanel(proposal);
      els.resultsSection.hidden = true;
      els.fixSection.hidden = true;
      setBanner("✓", "Proposal ready. Review and approve rules before running.");
      updateGuide("approve_rules");
    } catch (err) {
      setBanner("✗", `Analysis failed: ${err.message}`);
    } finally {
      els.analyzeBtn.disabled = false;
      els.analyzeBtn.removeAttribute("aria-busy");
    }
  }

  async function handleApproveRules() {
    if (!state.proposal) return;
    let parsedArgs;
    try {
      parsedArgs = JSON.parse(els.argsInput.value || "[]");
      if (!Array.isArray(parsedArgs)) {
        throw new Error("Args must be a JSON array");
      }
    } catch (err) {
      setBanner("✗", `Invalid args JSON: ${err.message}`);
      els.argsInput.focus();
      return;
    }

    const invariants = Array.from(
      els.invariantsList.querySelectorAll("input[type='checkbox']:checked")
    ).map((cb) => ({ name: cb.value, params: {} }));
    const riskyDates = els.riskyDatesInput.value
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);

    try {
      const approved = await apiJson(`/api/proposals/${state.proposal.proposal_id}/approve`, {
        method: "POST",
        body: JSON.stringify({
          invariants,
          risky_dates: riskyDates,
          args: parsedArgs,
          kwargs: {},
          tz_invariant: els.tzInvariantInput.checked,
          approved_by: "human",
        }),
      });
      populateApprovalPanel(approved);
      setBanner("✓", "Rules approved and logged to audit trail. You can now run the scan.");
      updateGuide("run_scan");
    } catch (err) {
      setBanner("✗", `Approval failed: ${err.message}`);
    }
  }

  function datePercentOnTimeline(isoDate, startIso = "2027-01-01", endIso = "2040-12-31") {
    const startMs = Date.parse(startIso);
    const endMs = Date.parse(endIso);
    const targetMs = Date.parse(isoDate);
    if (Number.isNaN(targetMs) || endMs <= startMs) return 50;
    const pct = ((targetMs - startMs) / (endMs - startMs)) * 100;
    return Math.max(2, Math.min(98, pct));
  }

  function renderTimeline(timeline, scan) {
    const start = timeline.start || "2027-01-01";
    const end = timeline.end || "2040-12-31";
    const markers = timeline.markers || [];
    const wrapper = document.createElement("div");
    wrapper.className = "timeline-wrapper";
    wrapper.setAttribute("role", "region");
    wrapper.setAttribute("aria-label", "2027 to 2040 failure timeline");

    const summary = document.createElement("p");
    summary.className = "hint";
    summary.textContent = scan.passed
      ? `✓ Scanned ${scan.dates_checked} daily dates (${start} to ${end}) with no failures.`
      : `✗ Earliest failure detected at ${scan.earliest_failing_date || "unknown date"} after checking ${scan.dates_checked} daily dates.`;

    const track = document.createElement("div");
    track.className = "timeline-track";

    markers.forEach((m, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "timeline-marker";
      btn.style.left = `${datePercentOnTimeline(m.date, start, end)}%`;
      btn.textContent = "!";
      btn.setAttribute(
        "aria-label",
        `Failure marker ${idx + 1}: Oracle ${m.oracle} on ${m.date}. ${m.message}`
      );
      btn.title = `${m.date} (Oracle ${m.oracle}): ${m.message}`;
      btn.addEventListener("click", () => {
        const card = document.getElementById(`failure-card-${m.case_id}`);
        if (card) {
          card.scrollIntoView({ behavior: "smooth", block: "center" });
          card.focus();
        }
      });
      btn.addEventListener("keydown", (event) => {
        const allMarkers = Array.from(track.querySelectorAll(".timeline-marker"));
        const pos = allMarkers.indexOf(btn);
        if (event.key === "ArrowRight" && pos < allMarkers.length - 1) {
          event.preventDefault();
          allMarkers[pos + 1].focus();
        } else if (event.key === "ArrowLeft" && pos > 0) {
          event.preventDefault();
          allMarkers[pos - 1].focus();
        }
      });
      track.appendChild(btn);
    });

    const axis = document.createElement("div");
    axis.className = "timeline-axis";
    ["2027", "2030", "2034", "2038", "2040"].forEach((year) => {
      const span = document.createElement("span");
      span.textContent = year;
      axis.appendChild(span);
    });

    wrapper.append(summary, track, axis);
    els.timelineContainer.innerHTML = "";
    els.timelineContainer.appendChild(wrapper);
  }

  function renderFailures(failures) {
    els.failuresContainer.innerHTML = "";
    if (!failures || failures.length === 0) {
      const clean = document.createElement("p");
      clean.className = "badge badge-pass";
      clean.innerHTML = `<span aria-hidden="true">&#10003;</span> ${t("confidenceNoFailure", "No failure found (not a safety guarantee)")}`;
      els.failuresContainer.appendChild(clean);
      return;
    }

    failures.forEach((f) => {
      const card = document.createElement("article");
      card.className = "failure-card";
      card.id = `failure-card-${f.case_id}`;
      card.tabIndex = -1;
      card.setAttribute("aria-label", `Failure ${f.case_id} on ${f.frozen_time || "unknown date"}`);

      const header = document.createElement("div");
      header.className = "failure-card-header";
      header.innerHTML = `
        <span class="badge badge-fail"><span aria-hidden="true">&#10007;</span> ${t("confidenceFailureProven", "Failure proven (replay it yourself)")} <span class="advanced-only">· Oracle ${f.oracle}</span></span>
        <span><strong>Date:</strong> <code>${f.frozen_time || "N/A"}</code> <span class="advanced-only">(${f.tz})</span></span>
      `;

      const impact = document.createElement("p");
      impact.className = "failure-impact";
      impact.textContent = f.impact;

      const detail = document.createElement("p");
      detail.className = "advanced-only";
      detail.textContent = f.message;

      const replayBox = document.createElement("div");
      replayBox.className = "replay-box advanced-only";
      const codeEl = document.createElement("code");
      codeEl.textContent = f.replay_command;
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-secondary";
      copyBtn.textContent = "Copy Replay";
      copyBtn.setAttribute("aria-label", `Copy replay command for ${f.case_id}`);
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(f.replay_command);
          setBanner("✓", `Copied replay command: ${f.replay_command}`);
        } catch {
          setBanner("⚠", `Replay command: ${f.replay_command}`);
        }
        updateGuide("replay_copied");
      });
      replayBox.append(codeEl, copyBtn);

      card.append(header, impact, detail, replayBox);
      els.failuresContainer.appendChild(card);
    });
  }

  function renderWarnings(warnings) {
    els.warningsContainer.innerHTML = "";
    if (!warnings || warnings.length === 0) return;
    const box = document.createElement("div");
    box.className = "warning-list";
    box.setAttribute("role", "region");
    box.setAttribute("aria-label", "Static stale-assumption warnings");
    const heading = document.createElement("strong");
    heading.innerHTML = `<span aria-hidden="true">&#9888;</span> ${t("confidenceWarning", "Warning (stale-assumption pattern, not proven)")}`;
    const ul = document.createElement("ul");
    warnings.forEach((w) => {
      const li = document.createElement("li");
      li.textContent = w.message;
      ul.appendChild(li);
    });
    box.append(heading, ul);
    els.warningsContainer.appendChild(box);
  }

  function renderSimpleClockCard(data) {
    if (!els.simpleClockCard) return;
    els.simpleClockCard.hidden = false;
    const earliest =
      (data.scan && data.scan.earliest_failing_date) ||
      (data.failures && data.failures[0] && data.failures[0].frozen_time) ||
      null;
    const impact =
      (data.failures && data.failures[0] && data.failures[0].impact) ||
      t("simpleNoDate", "No failure date found in 2027–2040 (not a safety guarantee).");

    els.simpleClockCard.innerHTML = "";
    const heading = document.createElement("h3");
    heading.textContent = t("simpleClockTitle", "Doomsday Clock Verdict");
    const dateLine = document.createElement("p");
    dateLine.className = earliest ? "simple-clock-date" : "simple-clock-date clean";
    dateLine.textContent = earliest
      ? `Earliest break date: ${earliest.slice(0, 10)}`
      : "No break date found in 2027–2040";
    const impactEl = document.createElement("p");
    impactEl.className = "failure-impact";
    impactEl.textContent = impact;
    els.simpleClockCard.append(heading, dateLine, impactEl);
  }

  function applyViewMode(isSimple) {
    state.simpleMode = Boolean(isSimple);
    document.body.classList.toggle("simple-mode", state.simpleMode);
    if (els.viewModeToggle) {
      els.viewModeToggle.setAttribute("aria-pressed", String(state.simpleMode));
      els.viewModeToggle.textContent = state.simpleMode
        ? t("modeAdvanced", "Advanced mode")
        : t("modeSimple", "Simple mode");
    }
  }

  function renderTrustPanel(trust) {
    if (!els.trustPanel || !trust) return;
    els.trustPanel.hidden = false;
    const sections = [
      { title: t("trustTested", "What was tested"), items: trust.what_was_tested || [] },
      { title: t("trustNotTested", "What was NOT tested"), items: trust.what_was_not_tested || [] },
      { title: t("trustAiInvolved", "Where AI was involved"), items: trust.where_ai_was_involved || [] },
      {
        title: t("trustMeasuredByCode", "What was measured by running code"),
        items: trust.what_was_measured_by_code || [],
      },
    ];
    els.trustPanel.innerHTML = "";
    const heading = document.createElement("h3");
    heading.textContent = t("trustPanelHeading", "Trust & Verification Breakdown");
    const grid = document.createElement("div");
    grid.className = "trust-grid";
    sections.forEach((sec) => {
      const box = document.createElement("div");
      box.className = "trust-box";
      const h4 = document.createElement("h4");
      h4.textContent = sec.title;
      const ul = document.createElement("ul");
      sec.items.forEach((item) => {
        const li = document.createElement("li");
        li.textContent = item;
        ul.appendChild(li);
      });
      box.append(h4, ul);
      grid.appendChild(box);
    });
    els.trustPanel.append(heading, grid);
  }

  async function handleRunScan() {
    if (!state.proposal || !state.proposal.approved) {
      setBanner("⚠", "Approve rules before running the scan.");
      return;
    }
    els.runScanBtn.disabled = true;
    setBanner("⏳", "Running 2027–2040 daily scan and approved oracles in sandbox...");
    try {
      const data = await apiJson(`/api/proposals/${state.proposal.proposal_id}/run`, {
        method: "POST",
      });
      state.runData = data;
      els.resultsSection.hidden = false;
      const status = data.verdict_status || (data.passed ? "no_failure_found" : "failure_proven");
      const label = data.confidence_label || t("confidenceNoFailure", "No failure found (not a safety guarantee)");
      if (status === "inconclusive") {
        setBadge(els.runStatusBadge, "warn", "&#63;", label);
        els.suggestFixBtn.hidden = true;
        setBanner("⚠", label);
      } else if (status === "failure_proven") {
        setBadge(els.runStatusBadge, "fail", "&#10007;", label);
        els.suggestFixBtn.hidden = false;
        setBanner("✗", `${label} — ${data.failures.length} failure(s) found.`);
      } else if (status === "warning") {
        setBadge(els.runStatusBadge, "warn", "&#9888;", label);
        els.suggestFixBtn.hidden = true;
        setBanner("⚠", label);
      } else {
        setBadge(els.runStatusBadge, "pass", "&#10003;", label);
        els.suggestFixBtn.hidden = true;
        setBanner("✓", label);
      }
      renderSimpleClockCard(data);
      renderTimeline(data.timeline, data.scan);
      renderFailures(data.failures);
      renderWarnings(data.warnings);
      renderTrustPanel(data.trust);
      updateGuide(status === "failure_proven" ? "failures_found" : "clean_result");
    } catch (err) {
      setBanner("✗", `Run failed: ${err.message}`);
    } finally {
      els.runScanBtn.disabled = false;
    }
  }

  function renderDiff(diffText) {
    els.fixDiff.innerHTML = "";
    (diffText || "").split("\n").forEach((line) => {
      const span = document.createElement("span");
      span.className = "diff-line";
      if (line.startsWith("+") && !line.startsWith("+++")) {
        span.classList.add("diff-add");
      } else if (line.startsWith("-") && !line.startsWith("---")) {
        span.classList.add("diff-del");
      } else if (line.startsWith("@@")) {
        span.classList.add("diff-hunk");
      }
      span.textContent = line;
      els.fixDiff.appendChild(span);
    });
  }

  function renderFixComparison(fix) {
    const beforeBadge = fix.before_passed
      ? `<span class="badge badge-pass"><span aria-hidden="true">&#10003;</span> Passed</span>`
      : `<span class="badge badge-fail"><span aria-hidden="true">&#10007;</span> Failed</span>`;
    const origBadge = fix.passed_original
      ? `<span class="badge badge-pass"><span aria-hidden="true">&#10003;</span> Passed Original</span>`
      : `<span class="badge badge-fail"><span aria-hidden="true">&#10007;</span> Failed Original</span>`;
    const heldBadge = fix.passed_held_out
      ? `<span class="badge badge-pass"><span aria-hidden="true">&#10003;</span> Passed Held-Out</span>`
      : `<span class="badge badge-fail"><span aria-hidden="true">&#10007;</span> Failed Held-Out</span>`;

    els.fixComparison.innerHTML = `
      <div class="comparison-grid" role="region" aria-label="Before and after fix verification">
        <div class="comparison-card">
          <h3>Before Fix</h3>
          ${beforeBadge}
        </div>
        <div class="comparison-card">
          <h3>After Fix (Original Cases)</h3>
          ${origBadge}
        </div>
        <div class="comparison-card">
          <h3>After Fix (Held-Out Dates)</h3>
          ${heldBadge}
        </div>
      </div>
    `;
  }

  async function handleSuggestFix() {
    if (!state.runData) return;
    els.suggestFixBtn.disabled = true;
    setBanner("⏳", "Generating fix proposal and retesting on original + held-out dates...");
    try {
      const fix = await apiJson(`/api/reports/${state.runData.report_id}/fix`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      state.fixData = fix;
      els.fixSection.hidden = false;
      renderFixComparison(fix);
      renderDiff(fix.diff);
      setBadge(els.fixStatusBadge, "pending", "&#128274;", "Awaiting Approval");
      els.approveFixBtn.disabled = false;
      setBanner(
        fix.repair_succeeded ? "✓" : "⚠",
        fix.repair_succeeded
          ? "Proposed fix passed original and held-out dates. Review diff and approve to apply."
          : "Proposed fix did not pass all checks. Review diff before deciding."
      );
      updateGuide("approve_fix");
    } catch (err) {
      setBanner("✗", `Fix proposal failed: ${err.message}`);
    } finally {
      els.suggestFixBtn.disabled = false;
    }
  }

  async function handleApproveFix() {
    if (!state.fixData) return;
    els.approveFixBtn.disabled = true;
    try {
      const approved = await apiJson(`/api/fixes/${state.fixData.fix_id}/approve`, {
        method: "POST",
        body: JSON.stringify({ approved_by: "human" }),
      });
      state.fixData = approved;
      setBadge(els.fixStatusBadge, "pass", "&#10003;", "Approved & Applied");
      els.codeInput.value = approved.proposed_code;
      setBanner("✓", `Fix approved by ${approved.approved_by} and recorded in audit log.`);
      updateGuide("fix_applied");
    } catch (err) {
      setBanner("✗", `Could not approve fix: ${err.message}`);
      els.approveFixBtn.disabled = false;
    }
  }

  async function handleSubmitFeedback(event) {
    event.preventDefault();
    const reason = (els.feedbackReason && els.feedbackReason.value || "").trim();
    if (!reason) {
      setBanner("⚠", "Please describe what looked wrong before saving feedback.");
      if (els.feedbackReason) els.feedbackReason.focus();
      return;
    }
    try {
      await apiJson("/api/feedback", {
        method: "POST",
        body: JSON.stringify({
          report_id: state.runData ? state.runData.report_id : null,
          verdict_status: state.runData ? state.runData.verdict_status : null,
          reason,
        }),
      });
      els.feedbackReason.value = "";
      els.feedbackPanel.hidden = true;
      setBanner("✓", t("feedbackSaved", "Thank you — feedback saved locally to feedback.jsonl."));
    } catch (err) {
      setBanner("✗", `Could not save feedback: ${err.message}`);
    }
  }

  async function init() {
    try {
      state.strings = await apiJson("/static/strings.json");
    } catch {
      state.strings = {};
    }
    try {
      const health = await apiJson("/api/health");
      state.availableInvariants = health.invariants || [];
      updateResponseSourceBadge(health.response_source || "recorded");
    } catch {
      state.availableInvariants = ["valid_iso_date", "non_negative", "same_or_earlier_dom"];
      updateResponseSourceBadge("recorded");
    }
    if (els.viewModeToggle) {
      els.viewModeToggle.addEventListener("click", () => applyViewMode(!state.simpleMode));
    }
    els.loadDemoBtn.addEventListener("click", loadDemo);
    els.analyzeForm.addEventListener("submit", handleAnalyze);
    els.approveRulesBtn.addEventListener("click", handleApproveRules);
    els.runScanBtn.addEventListener("click", handleRunScan);
    els.suggestFixBtn.addEventListener("click", handleSuggestFix);
    els.approveFixBtn.addEventListener("click", handleApproveFix);
    if (els.reportWrongBtn && els.feedbackPanel) {
      els.reportWrongBtn.addEventListener("click", () => {
        els.feedbackPanel.hidden = !els.feedbackPanel.hidden;
        if (!els.feedbackPanel.hidden && els.feedbackReason) {
          els.feedbackReason.focus();
        }
      });
      els.feedbackPanel.addEventListener("submit", handleSubmitFeedback);
      if (els.cancelFeedbackBtn) {
        els.cancelFeedbackBtn.addEventListener("click", () => {
          els.feedbackPanel.hidden = true;
        });
      }
    }
    if (els.guideToggleBtn && els.guidePopup) {
      els.guideToggleBtn.addEventListener("click", () => {
        const isCollapsed = els.guidePopup.classList.contains("collapsed");
        setGuideCollapsed(!isCollapsed);
      });
      els.guidePopup.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !els.guidePopup.classList.contains("collapsed")) {
          setGuideCollapsed(true);
          els.guideToggleBtn.focus();
        }
      });
    }
    if (els.guideActionBtn) {
      els.guideActionBtn.addEventListener("click", () => {
        if (!guideTargetEl) return;
        guideTargetEl.scrollIntoView({ behavior: "smooth", block: "center" });
        if (typeof guideTargetEl.focus === "function" && !guideTargetEl.disabled) {
          guideTargetEl.focus();
        }
      });
    }
    updateGuide("start");
  }

  window.ExpiryApp = { state, els, setBanner, setBadge, apiJson, updateGuide };
  document.addEventListener("DOMContentLoaded", init);
})();
