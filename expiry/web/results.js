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

    const heading = document.createElement("h3");
    heading.textContent = `Run ${run.run_id} (${run.mode} mode · ${(run.tasks || []).length} tasks · ${run.samples} sample(s))`;
    section.appendChild(heading);

    const tableWrap = document.createElement("div");
    tableWrap.className = "table-scroll";

    const table = document.createElement("table");
    table.className = "results-table";
    table.innerHTML = `
      <thead>
        <tr>
          <th scope="col">Model</th>
          <th scope="col">Status</th>
          <th scope="col">Failure Rate (95% Wilson CI)</th>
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
      const statusHtml =
        ms.failed_runs === 0
          ? `<span class="badge badge-pass"><span aria-hidden="true">&#10003;</span> Clean</span>`
          : `<span class="badge badge-fail"><span aria-hidden="true">&#10007;</span> ${ms.failed_runs}/${ms.total_runs} Failed</span>`;
      const repairCell =
        rs.total > 0
          ? `${rs.count}/${rs.total} ${fmtPct(rs.rate)} (${fmtPct(rs.ci_95[0])}–${fmtPct(rs.ci_95[1])})`
          : "—";

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><code>${modelName}</code></td>
        <td>${statusHtml}</td>
        <td>${fmtPct(fr.rate)} (${fmtPct(fr.ci_95[0])}–${fmtPct(fr.ci_95[1])})</td>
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
