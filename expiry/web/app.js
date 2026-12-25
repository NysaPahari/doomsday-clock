/* Expiry Date vanilla frontend (input & rule approval) */
(() => {
  const state = {
    availableInvariants: [],
    proposal: null,
    runData: null,
    fixData: null,
  };

  const els = {
    banner: document.getElementById("status-banner"),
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
    timelineContainer: document.getElementById("timeline-container"),
    failuresContainer: document.getElementById("failures-container"),
    warningsContainer: document.getElementById("warnings-container"),
    fixTriggerRow: document.getElementById("fix-trigger-row"),
    suggestFixBtn: document.getElementById("suggest-fix-btn"),
    fixSection: document.getElementById("fix-section"),
    fixStatusBadge: document.getElementById("fix-status-badge"),
    fixComparison: document.getElementById("fix-comparison"),
    fixDiff: document.getElementById("fix-diff"),
    approveFixBtn: document.getElementById("approve-fix-btn"),
  };

  function setBanner(icon, message) {
    els.banner.hidden = false;
    els.banner.textContent = `${icon} ${message}`;
  }

  function setBadge(el, kind, icon, text) {
    el.className = `badge badge-${kind}`;
    el.innerHTML = `<span aria-hidden="true">${icon}</span> ${text}`;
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
    } catch (err) {
      setBanner("✗", `Could not load demo: ${err.message}`);
    }
  }

  async function handleAnalyze(event) {
    event.preventDefault();
    const code = els.codeInput.value.trim();
    if (!code) {
      setBanner("⚠", "Please paste Python code before analyzing.");
      els.codeInput.focus();
      return;
    }
    els.analyzeBtn.disabled = true;
    setBanner("⏳", "Analyzing code and proposing rules (no code executed yet)...");
    try {
      const proposal = await apiJson("/api/analyze", {
        method: "POST",
        body: JSON.stringify({
          code,
          description: els.descriptionInput.value.trim(),
        }),
      });
      populateApprovalPanel(proposal);
      els.resultsSection.hidden = true;
      els.fixSection.hidden = true;
      setBanner("✓", "Proposal ready. Review and approve rules before running.");
    } catch (err) {
      setBanner("✗", `Analysis failed: ${err.message}`);
    } finally {
      els.analyzeBtn.disabled = false;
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
    } catch (err) {
      setBanner("✗", `Approval failed: ${err.message}`);
    }
  }

  async function init() {
    try {
      const health = await apiJson("/api/health");
      state.availableInvariants = health.invariants || [];
    } catch {
      state.availableInvariants = ["valid_iso_date", "non_negative", "same_or_earlier_dom"];
    }
    els.loadDemoBtn.addEventListener("click", loadDemo);
    els.analyzeForm.addEventListener("submit", handleAnalyze);
    els.approveRulesBtn.addEventListener("click", handleApproveRules);
  }

  window.ExpiryApp = { state, els, setBanner, setBadge, apiJson };
  document.addEventListener("DOMContentLoaded", init);
})();
