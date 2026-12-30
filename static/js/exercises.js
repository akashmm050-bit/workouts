/* Exercise Library: filtering, detail modal, AI single/batch analysis, dynamic PDF/CSV links */

(function () {
  "use strict";

  const grid = document.getElementById("exerciseGrid");
  if (!grid) return;

  const cards = Array.from(grid.querySelectorAll("[data-ex-card]"));
  const catButtons = Array.from(document.querySelectorAll("[data-cat-tab]"));
  const diffSelect = document.getElementById("filterDifficulty");
  const locSelect = document.getElementById("filterLocation");
  const searchInput = document.getElementById("filterSearch");
  const countEl = document.getElementById("exerciseCount");
  const emptyEl = document.getElementById("exerciseEmpty");
  const pdfLink = document.getElementById("exportExPdf");
  const csvLink = document.getElementById("exportExCsv");
  const batchBtn = document.getElementById("analyzeBatchBtn");
  const batchBox = document.getElementById("batchAnalysisBox");

  let activeCategory = new URLSearchParams(window.location.search).get("category") || "All";

  function syncTabs() {
    catButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-cat-tab") === activeCategory);
    });
  }

  function updateExportLinks() {
    const params = new URLSearchParams({
      category: activeCategory,
      difficulty: diffSelect ? diffSelect.value : "All",
      location: locSelect ? locSelect.value : "All",
      search: searchInput ? searchInput.value.trim() : "",
    });
    if (pdfLink) pdfLink.href = `/api/export/exercises.pdf?${params.toString()}`;
    if (csvLink) csvLink.href = `/api/export/exercises.csv?${params.toString()}`;
  }

  function applyFilters() {
    const diff = diffSelect ? diffSelect.value : "All";
    const loc = locSelect ? locSelect.value : "All";
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();

    let visible = 0;
    cards.forEach((card) => {
      const cCat = card.getAttribute("data-category");
      const cDiff = card.getAttribute("data-difficulty");
      const cLoc = card.getAttribute("data-location");
      const cSearch = card.getAttribute("data-search").toLowerCase();

      const matchCat = activeCategory === "All" || cCat === activeCategory;
      const matchDiff = diff === "All" || cDiff === diff;
      const matchLoc = loc === "All" || cLoc === loc || cLoc === "Both";
      const matchQ = !q || cSearch.includes(q);

      const show = matchCat && matchDiff && matchLoc && matchQ;
      card.style.display = show ? "" : "none";
      if (show) visible += 1;
    });

    if (countEl) countEl.textContent = `${visible} exercise${visible === 1 ? "" : "s"} shown`;
    if (emptyEl) emptyEl.style.display = visible === 0 ? "block" : "none";
    updateExportLinks();
  }

  async function runSingleAiAnalysis(exId, exName) {
    const title = document.getElementById("aiModalTitle");
    const body = document.getElementById("aiModalBody");
    if (!title || !body) return;
    title.textContent = `AI Analysis — ${exName || "Exercise"}`;
    body.innerHTML = `<div style="text-align:center; padding:2.5rem;" class="text-muted">Evaluating biometrics &amp; 31 IF–THEN rules…</div>`;
    window.openModal("aiModal");

    try {
      const res = await window.apiFetch(`/api/exercises/${exId}/analyze`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      const badgeCls =
        res.verdict_tone === "green"
          ? "badge-green"
          : res.verdict_tone === "red"
          ? "badge-red"
          : res.verdict_tone === "amber"
          ? "badge-amber"
          : "badge-sky";

      const supportHtml = res.supporting_rules.length
        ? res.supporting_rules
            .map(
              (r) => `<div style="font-size:0.83rem; margin-bottom:0.35rem;"><span class="badge badge-rule">${window.escapeHtml(r.rule_code)}</span> <strong>${window.escapeHtml(r.name)}</strong> (P=${r.priority}) — ${window.escapeHtml(r.reason)}</div>`
            )
            .join("")
        : `<p class="text-muted mb-0" style="font-size:0.84rem;">No direct goal rule explicitly names this exercise; evaluated via general biometric &amp; equipment compatibility.</p>`;

      const blockHtml = res.blocking_rules.length
        ? res.blocking_rules
            .map(
              (r) => `<div class="alert alert-danger mb-1" style="padding:0.55rem 0.75rem; font-size:0.82rem;"><div><span class="badge badge-red">${window.escapeHtml(r.rule_code)}</span> <strong>${window.escapeHtml(r.name)}</strong> (P=${r.priority}) — ${window.escapeHtml(r.reason)}</div></div>`
            )
            .join("")
        : `<span class="badge badge-green">✓ Zero conflicting safety or constraint rules</span>`;

      const insightsHtml = res.ai_insights.map((i) => `<li>${window.escapeHtml(i)}</li>`).join("");
      const altsHtml = res.alternatives.length
        ? res.alternatives
            .map(
              (a) => `<button type="button" class="btn btn-outline btn-sm" data-jump-ai="${a.id}" data-jump-name="${window.escapeHtml(a.name)}">${window.escapeHtml(a.name)} (${a.duration_min}m)</button>`
            )
            .join(" ")
        : `<span class="text-muted">None available</span>`;

      body.innerHTML = `
        <div class="flex-between mb-2" style="gap:1rem;">
          <div>
            <span class="badge ${badgeCls}">${window.escapeHtml(res.verdict)}</span>
            <h4 class="mt-1 mb-0">${window.escapeHtml(res.exercise.name)}</h4>
            <p class="text-muted mb-0" style="font-size:0.82rem;">Evaluated for BMI ${res.profile_snapshot.bmi} (${window.escapeHtml(res.profile_snapshot.bmi_category)}) · ${window.escapeHtml(res.profile_snapshot.fitness_goal)} · ${window.escapeHtml(res.profile_snapshot.experience_level)} · ${window.escapeHtml(res.profile_snapshot.workout_location)}</p>
          </div>
          <div class="ai-score-badge ${res.verdict_tone}">${res.compatibility_score}</div>
        </div>

        <div class="alert alert-info mb-2" style="font-size:0.85rem;">
          <div><strong>Personalized Prescription:</strong> ${window.escapeHtml(res.personalized_prescription)}<br>
          <strong>Weight-Adjusted Burn:</strong> ~${res.weight_adjusted_calories} kcal (${res.profile_snapshot.weight_kg} kg body weight)</div>
        </div>

        <h4>AI Insights for Your Body</h4>
        <ul style="padding-left:1.2rem; font-size:0.86rem; color:var(--text-700); display:flex; flex-direction:column; gap:0.35rem; margin-bottom:1rem;">${insightsHtml}</ul>

        <h4>Supporting IF–THEN Rules</h4>
        <div class="mb-2">${supportHtml}</div>

        <h4>Blocking / Conflict Rules</h4>
        <div class="mb-2">${blockHtml}</div>

        <h4 class="mt-2">Smart Alternative Recommendations</h4>
        <div class="flex-wrap">${altsHtml}</div>
      `;

      body.querySelectorAll("[data-jump-ai]").forEach((btn) => {
        btn.addEventListener("click", () => {
          runSingleAiAnalysis(btn.getAttribute("data-jump-ai"), btn.getAttribute("data-jump-name"));
        });
      });
    } catch (err) {
      body.innerHTML = `<div class="alert alert-danger">${window.escapeHtml(err.message)}</div>`;
    }
  }

  document.querySelectorAll("[data-ai-analyze]").forEach((btn) => {
    btn.addEventListener("click", () => {
      runSingleAiAnalysis(btn.getAttribute("data-ai-analyze"), btn.getAttribute("data-ex-name"));
    });
  });

  if (batchBtn && batchBox) {
    batchBtn.addEventListener("click", async () => {
      const orig = batchBtn.textContent;
      batchBtn.disabled = true;
      batchBtn.textContent = "Analyzing…";
      try {
        const res = await window.apiFetch("/api/exercises/analyze-batch", {
          method: "POST",
          body: JSON.stringify({
            category: activeCategory,
            difficulty: diffSelect ? diffSelect.value : "All",
            location: locSelect ? locSelect.value : "All",
          }),
        });
        const picks = res.top_picks
          .map(
            (p) => `<button type="button" class="badge badge-green" style="cursor:pointer; font-size:0.78rem; padding:0.35rem 0.7rem;" data-batch-ai="${p.id}" data-batch-name="${window.escapeHtml(p.name)}">★ ${window.escapeHtml(p.name)} · ${p.score}%</button>`
          )
          .join(" ");
        const avoids = res.avoid_list.length
          ? res.avoid_list
              .map(
                (p) => `<button type="button" class="badge badge-red" style="cursor:pointer; font-size:0.78rem; padding:0.35rem 0.7rem;" data-batch-ai="${p.id}" data-batch-name="${window.escapeHtml(p.name)}">⚠ ${window.escapeHtml(p.name)} · ${p.score}%</button>`
              )
              .join(" ")
          : `<span class="badge badge-green">No safety conflicts detected in this filter!</span>`;

        batchBox.style.display = "block";
        batchBox.innerHTML = `
          <div class="ai-panel">
            <div class="flex-between mb-2">
              <div>
                <span class="badge badge-rule">AI BATCH COMPATIBILITY SCAN</span>
                <h3 class="mt-1 mb-0" style="font-size:1.15rem;">${window.escapeHtml(res.summary)}</h3>
              </div>
              <button type="button" class="btn btn-ghost-light btn-sm" id="closeBatchBtn">Dismiss</button>
            </div>
            <div class="mb-2"><strong style="font-size:0.8rem; color:var(--green-300);">TOP MATCHES FOR YOU:</strong><div class="flex-wrap mt-1">${picks || '<span class="text-muted">None</span>'}</div></div>
            <div><strong style="font-size:0.8rem; color:#fca5a5;">SAFETY CONFLICTS TO AVOID:</strong><div class="flex-wrap mt-1">${avoids}</div></div>
          </div>
        `;
        document.getElementById("closeBatchBtn").addEventListener("click", () => {
          batchBox.style.display = "none";
        });
        batchBox.querySelectorAll("[data-batch-ai]").forEach((b) => {
          b.addEventListener("click", () => runSingleAiAnalysis(b.getAttribute("data-batch-ai"), b.getAttribute("data-batch-name")));
        });
        window.showToast(`AI analyzed ${res.analyzed_count} exercises!`);
      } catch (err) {
        window.showToast(err.message, true);
      } finally {
        batchBtn.disabled = false;
        batchBtn.textContent = orig;
      }
    });
  }

  catButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeCategory = btn.getAttribute("data-cat-tab");
      syncTabs();
      applyFilters();
    });
  });

  if (diffSelect) diffSelect.addEventListener("change", applyFilters);
  if (locSelect) locSelect.addEventListener("change", applyFilters);
  if (searchInput) searchInput.addEventListener("input", applyFilters);

  document.querySelectorAll("[data-open-exercise]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const ex = JSON.parse(btn.getAttribute("data-open-exercise"));
      document.getElementById("exModalTitle").textContent = ex.name;
      const steps = (ex.instructions || [])
        .map((s, i) => `<li><strong>Step ${i + 1}:</strong> ${window.escapeHtml(s)}</li>`)
        .join("");
      const contras = (ex.contraindications || []).length
        ? ex.contraindications.map((c) => `<span class="badge badge-red">${window.escapeHtml(c)}</span>`).join(" ")
        : '<span class="badge badge-green">Suitable for most users</span>';

      document.getElementById("exModalBody").innerHTML = `
        <div class="cat-card-media mb-2" style="border-radius:14px;">
          <img src="${window.escapeHtml(ex.image_url)}" alt="${window.escapeHtml(ex.name)}">
        </div>
        <div class="flex-between mb-2">
          <div class="flex-wrap">
            <span class="badge badge-navy">${window.escapeHtml(ex.category)}</span>
            <span class="badge badge-green">${window.escapeHtml(ex.difficulty)}</span>
            <span class="badge badge-slate">${ex.duration_min} min</span>
            <span class="badge badge-slate">~${ex.calories_per_session} kcal</span>
            <span class="badge ${ex.is_low_impact ? "badge-green" : "badge-amber"}">${ex.is_low_impact ? "Low Impact" : "High Impact"}</span>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="modalAiBtn">✦ Analyze with AI</button>
        </div>
        <p><strong>Prescription:</strong> ${window.escapeHtml(ex.sets_reps)} &nbsp;|&nbsp; <strong>Rest:</strong> ${ex.rest_seconds}s</p>
        <p><strong>Target Muscles:</strong> ${window.escapeHtml(ex.target_muscles)}</p>
        <p><strong>Location:</strong> ${window.escapeHtml(ex.location)} &nbsp;|&nbsp; <strong>Equipment:</strong> ${window.escapeHtml((ex.equipment_required || ["None"]).join(", "))}</p>
        <h4>How to Perform</h4>
        <ol style="padding-left:1.25rem; display:flex; flex-direction:column; gap:0.42rem;">${steps}</ol>
        <div class="alert alert-warning mt-2"><div><strong>Safety Guidance:</strong> ${window.escapeHtml(ex.safety_notes)}</div></div>
        <div class="mt-2"><strong style="font-size:0.84rem;">Contraindications:</strong> <div class="flex-wrap mt-1">${contras}</div></div>
      `;
      document.getElementById("modalAiBtn").addEventListener("click", () => {
        window.closeModal("exerciseModal");
        runSingleAiAnalysis(ex.id, ex.name);
      });
      window.openModal("exerciseModal");
    });
  });

  syncTabs();
  applyFilters();
})();
