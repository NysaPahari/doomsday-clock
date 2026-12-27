/* Benchmark results viewer reading /api/results (backed by results/runs/) */
(() => {
  const statusEl = document.getElementById("results-status");
  const rootEl = document.getElementById("results-root");
  const refreshBtn = document.getElementById("refresh-results-btn");

  function fmtPct(v) {
    return `${(Number(v || 0) * 100).toFixed(1)}%`;
  }

  function renderRun(run) {
    const section = document.createElement("article");
    section.className = "run-card";
    section.setAttribute("aria-label", `Benchmark run ${run.run_id}`);

    const suite = run.suite || "core";
    const suiteLabel = suite === "extended" ? "Extended suite (separate)" : "Core 20-task benchmark";
    const heading = document.createElement("h3");
    heading.textContent = `Run ${run.run_id} [${suiteLabel}] (${run.mode} mode · ${(run.tasks || []).length} tasks · ${run.samples} sample(s))`;
    section.appendChild(heading);

    const hasIncomplete =
      Boolean(run.incomplete_comparison) ||
      Object.values(run.models || {}).some((ms) => Boolean(ms.incomplete_comparison));
    if (hasIncomplete) {
      const warn = document.createElement("div");
      warn.className = "warning-list";
      warn.setAttribute("role", "alert");
      warn.innerHTML =
        "<strong><span aria-hidden='true'>&#9888;</span> INCOMPLETE COMPARISON:</strong> " +
        "More than 10% of generations failed to complete for at least one model. " +
        "Failure rates below are computed over completed generations only; generation errors are listed separately.";
      section.appendChild(warn);
    }

    const tableWrap = document.createElement("div");
    tableWrap.className = "table-scroll";

    const table = document.createElement("table");
    table.className = "results-table";
    table.innerHTML = `
      <thead>
        <tr>
          <th scope="col">Model</th>
          <th scope="col">Completed / Total</th>
          <th scope="col">Status</th>
          <th scope="col">Failure Rate (95% Wilson CI)</th>
          <th scope="col">Generation Errors</th>
          <th scope="col">Oracle A</th>
          <th scope="col">Oracle B</th>
          <th scope="col">Oracle C</th>
          <th scope="col">Oracle D</th>
          <th scope="col">Warnings (E)</th>
          <th scope="col">Median Earliest Failing Date</th>
          <th scope="col">Repair Success (95% Wilson CI)</th>
        </tr>
      </thead>
      <tbody></tbody>
    `;

    const tbody = table.querySelector("tbody");
    Object.entries(run.models || {}).forEach(([modelName, ms]) => {
      const fr = ms.failure_rate || { count: 0, total: 0, rate: 0, ci_95: [0, 0] };
      const ob = ms.oracle_breakdown || {};
      const rs = ms.repair_success_rate || { count: 0, total: 0, rate: 0, ci_95: [0, 0] };
      const completed = ms.completed_runs !== undefined ? ms.completed_runs : ms.total_runs;
      const genErrors =
        ms.generation_errors !== undefined ? ms.generation_errors : ms.empty_or_blocked_count || 0;
      const statusHtml =
        ms.failed_runs === 0
          ? `<span class="badge badge-pass"><span aria-hidden="true">&#10003;</span> Clean</span>`
          : `<span class="badge badge-fail"><span aria-hidden="true">&#10007;</span> ${ms.failed_runs}/${completed} Failed</span>`;
      const genErrBadge = ms.incomplete_comparison
        ? `<span class="badge badge-warn"><span aria-hidden="true">&#9888;</span> ${genErrors} (INCOMPLETE)</span>`
        : `${genErrors}`;
      const repairCell =
        rs.total > 0
          ? `${rs.count}/${rs.total} ${fmtPct(rs.rate)} (${fmtPct(rs.ci_95[0])}–${fmtPct(rs.ci_95[1])})`
          : "—";

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><code>${modelName}</code></td>
        <td>${completed}/${ms.total_runs}</td>
        <td>${statusHtml}</td>
        <td>${fr.total > 0 ? `${fr.count}/${fr.total} ${fmtPct(fr.rate)} (${fmtPct(fr.ci_95[0])}–${fmtPct(fr.ci_95[1])})` : "—"}</td>
        <td>${genErrBadge}</td>
        <td>${(ob.A && ob.A.count) || 0}</td>
        <td>${(ob.B && ob.B.count) || 0}</td>
        <td>${(ob.C && ob.C.count) || 0}</td>
        <td>${(ob.D && ob.D.count) || 0}</td>
        <td>${ms.warning_count || 0}</td>
        <td><code>${ms.median_earliest_failing_date || "—"}</code></td>
        <td>${repairCell}</td>
      `;
      tbody.appendChild(tr);
    });

    tableWrap.appendChild(table);
    section.appendChild(tableWrap);

    const cc = run.common_tasks_comparison;
    if (cc && cc.tasks_differ) {
      const nCommon = (cc.common_tasks || []).length;
      const ccBox = document.createElement("div");
      ccBox.className = "warning-list";
      ccBox.setAttribute("role", "region");
      ccBox.setAttribute("aria-label", "Common-tasks comparison");
      const rows = Object.entries(cc.per_model_failure_rate || {})
        .map(([m, r]) => {
          const cell =
            r.total > 0
              ? `${r.count}/${r.total} ${fmtPct(r.rate)} (${fmtPct(r.ci_95[0])}–${fmtPct(r.ci_95[1])})`
              : "—";
          return `<tr><td><code>${m}</code></td><td>${r.total}/${nCommon}</td><td>${cell}</td></tr>`;
        })
        .join("");
      ccBox.innerHTML = `
        <strong><span aria-hidden="true">&#9888;</span> Common-Tasks Comparison (${nCommon} task(s)):</strong>
        <p>Models were not evaluated on the same tasks. Cross-model comparisons are only valid on the common subset completed by all models.</p>
        <p><small><strong>Common tasks (${nCommon}):</strong> ${(cc.common_tasks || []).join(", ") || "none"}</small></p>
        <div class="table-scroll">
          <table class="results-table">
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col">Completed on Common Subset</th>
                <th scope="col">Failure Rate on Common Subset (95% Wilson CI)</th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      `;
      section.appendChild(ccBox);
    }

    return section;
  }

  async function loadResults() {
    statusEl.textContent = "⏳ Loading benchmark results...";
    rootEl.innerHTML = "";
    try {
      const resp = await fetch("/api/results");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      const runs = data.runs || [];
      if (runs.length === 0) {
        statusEl.textContent =
          "ℹ No benchmark runs found in results/runs/. Run `make bench` or `python -m expiry bench --smoke` first.";
        return;
      }
      statusEl.textContent = `✓ Loaded ${runs.length} benchmark run(s).`;
      runs.forEach((run) => rootEl.appendChild(renderRun(run)));
    } catch (err) {
      statusEl.textContent = `✗ Could not load benchmark results: ${err.message}`;
    }
  }

  refreshBtn.addEventListener("click", loadResults);
  document.addEventListener("DOMContentLoaded", loadResults);
})();
