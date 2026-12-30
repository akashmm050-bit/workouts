/* Production Rules Explorer + Auto AI Rule Simulator with PDF/CSV export & Save to My Plan */

(function () {
  "use strict";

  const ruleItems = Array.from(document.querySelectorAll("[data-rule-card]"));
  const catFilter = document.getElementById("ruleCatFilter");
  const typeFilter = document.getElementById("ruleTypeFilter");
  const ruleSearch = document.getElementById("ruleSearch");

  function filterRules() {
    const c = catFilter ? catFilter.value : "All";
    const t = typeFilter ? typeFilter.value : "All";
    const q = (ruleSearch ? ruleSearch.value : "").trim().toLowerCase();
    ruleItems.forEach((el) => {
      const matchC = c === "All" || el.getAttribute("data-category") === c;
      const matchT = t === "All" || el.getAttribute("data-type") === t;
      const matchQ = !q || el.textContent.toLowerCase().includes(q);
      el.style.display = matchC && matchT && matchQ ? "" : "none";
    });
  }

  if (catFilter) catFilter.addEventListener("change", filterRules);
  if (typeFilter) typeFilter.addEventListener("change", filterRules);
  if (ruleSearch) ruleSearch.addEventListener("input", filterRules);

  const simForm = document.getElementById("simForm");
  const simOutput = document.getElementById("simOutput");
  const simBtn = document.getElementById("simRunBtn");
  const autoToggle = document.getElementById("autoAnalyzeToggle");
  if (!simForm || !simOutput) return;

  const isAuth = simOutput.getAttribute("data-is-auth") === "true";
  let debounceTimer = null;

  function collectPayload() {
    const getVals = (name) =>
      Array.from(simForm.querySelectorAll(`input[name="${name}"]:checked`)).map((i) => i.value);
    return {
      age: Number(simForm.sim_age.value) || 28,
      gender: "Prefer not to say",
      weight_kg: Number(simForm.sim_weight.value) || 70,
      height_cm: Number(simForm.sim_height.value) || 172,
      fitness_goal: simForm.sim_goal.value,
      experience_level: simForm.sim_exp.value,
      available_time_min: Number(simForm.sim_time.value) || 30,
      workout_location: simForm.sim_loc.value,
      body_focus: simForm.sim_focus ? simForm.sim_focus.value : "Auto",
      days_per_week: simForm.sim_days ? Number(simForm.sim_days.value) : 4,
      equipment: getVals("sim_eq").length ? getVals("sim_eq") : ["None"],
      limitations: getVals("sim_lim").length ? getVals("sim_lim") : ["None"],
      preferences: getVals("sim_pref"),
      allow_custom_goal: true,
    };
  }

  async function downloadSimExport(fmt) {
    const payload = collectPayload();
    try {
      const resp = await fetch(`/api/export/simulation.${fmt}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) throw new Error("Export failed.");
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `fitrule_simulation_report.${fmt}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      window.showToast(`Downloaded simulation report (${fmt.toUpperCase()})!`);
    } catch (err) {
      window.showToast(err.message, true);
    }
  }

  async function runSimulation(e, silent = false) {
    if (e) e.preventDefault();
    const payload = collectPayload();
    const orig = simBtn.textContent;
    simBtn.disabled = true;
    simBtn.textContent = "✦ Analyzing Body & Rules…";

    try {
      const res = await window.apiFetch("/api/rules/simulate", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const ai = res.ai_analysis || {};

      const rulesHtml = res.matched_rules
        .map(
          (r) => `
          <div class="rule-item type-${window.escapeHtml(r.rule_type)}" style="padding:0.7rem 0.9rem;">
            <div class="flex-between">
              <div class="flex-wrap">
                <span class="badge badge-rule">${window.escapeHtml(r.rule_code)}</span>
                <strong>${window.escapeHtml(r.name)}</strong>
              </div>
              <div class="flex-wrap">
                <span class="badge badge-slate">P=${r.priority}</span>
                <span class="badge ${r.rule_type === "SAFETY" ? "badge-red" : r.rule_type === "FALLBACK" ? "badge-amber" : "badge-green"}">${window.escapeHtml(r.status)}</span>
              </div>
            </div>
            <div class="rule-expression">${window.escapeHtml(r.condition_text)}<br>${window.escapeHtml(r.action_text)}</div>
          </div>`
        )
        .join("");

      const conflictsHtml = res.conflict_resolution.length
        ? res.conflict_resolution
            .map(
              (c) => `<div class="conflict-item ${c.type === "RULE_OVERRIDE" ? "override" : ""}"><strong>${window.escapeHtml(c.type)}:</strong> ${window.escapeHtml(c.detail)}</div>`
            )
            .join("")
        : '<p class="text-muted" style="font-size:0.84rem; margin:0;">No conflicting rules occurred for this profile.</p>';

      const exHtml = res.exercises
        .map(
          (ex) => `
          <div style="padding:0.65rem 0.85rem; border:1px solid var(--border); border-radius:10px; background:#fff; display:flex; justify-content:space-between; gap:0.75rem; align-items:center;">
            <div>
              <strong>${window.escapeHtml(ex.name)}</strong> <span class="badge badge-slate">${window.escapeHtml(ex.category)}</span>
              <div style="font-size:0.77rem; color:var(--text-500); margin-top:0.2rem;">${window.escapeHtml(ex.why_recommended)}</div>
            </div>
            <div style="text-align:right; white-space:nowrap;">
              <span class="badge badge-green">${ex.assigned_duration_min} min</span>
              <div style="font-size:0.72rem; color:var(--text-500);">~${ex.assigned_calories} kcal</div>
            </div>
          </div>`
        )
        .join("");

      const weekHtml = (res.weekly_schedule || [])
        .map(
          (d) => `<div style="padding:0.45rem 0.65rem; border:1px solid var(--border); border-radius:8px; background:${d.is_rest_day ? "#f8fafc" : "#fff"}; font-size:0.77rem;">
            <strong>${window.escapeHtml(d.short_day)}</strong>: ${window.escapeHtml(d.focus)} (${d.duration_min}m)
          </div>`
        )
        .join("");

      simOutput.innerHTML = `
        <div class="ai-panel mb-2" style="padding:1.2rem 1.35rem;">
          <div class="flex-between mb-1">
            <span class="badge badge-green">${res.fallback_used ? "FALLBACK R99 ACTIVATED" : "AI PLAN AUTO-BUILT ✓"}</span>
            <span style="font-size:0.78rem; color:var(--green-300); font-weight:700;">Readiness ${ai.readiness_score || 92}%</span>
          </div>
          <h3 style="margin:0.2rem 0 0.3rem; font-size:1.22rem;">${window.escapeHtml(res.plan_title)}</h3>
          <p style="font-size:0.82rem; margin:0 0 0.7rem;">${window.escapeHtml(ai.archetype || "")} · ${window.escapeHtml(ai.recommended_split || "")}</p>
          <div class="ai-metric-grid" style="grid-template-columns:repeat(2,minmax(0,1fr)); margin:0.65rem 0;">
            <div class="ai-metric-box"><div class="ai-metric-label">Duration &amp; Burn</div><div class="ai-metric-value">${res.estimated_duration_min} min · ~${res.estimated_calories} kcal</div></div>
            <div class="ai-metric-box"><div class="ai-metric-label">BMI &amp; Target HR</div><div class="ai-metric-value">${res.derived_facts.bmi} (${window.escapeHtml(res.derived_facts.bmi_category)}) · ${window.escapeHtml(ai.target_hr_zone || "")}</div></div>
            <div class="ai-metric-box"><div class="ai-metric-label">Calorie Target</div><div class="ai-metric-value" style="font-size:0.82rem;">${window.escapeHtml(ai.daily_calorie_target || "")}</div></div>
            <div class="ai-metric-box"><div class="ai-metric-label">Protein &amp; Water</div><div class="ai-metric-value" style="font-size:0.82rem;">${window.escapeHtml(ai.protein_target || "")} · ${ai.hydration_liters || "2.2"} L</div></div>
          </div>
          <div class="export-group mt-2 no-print">
            ${isAuth ? `<button type="button" class="btn btn-primary btn-sm" id="saveSimPlanBtn">Save as My Workout Plan</button>` : `<a href="/login?next=/rules" class="btn btn-primary btn-sm">Log in to Save Plan</a>`}
            <button type="button" class="btn btn-ghost-light btn-sm" id="simPdfBtn">↓ PDF Report</button>
            <button type="button" class="btn btn-ghost-light btn-sm" id="simCsvBtn">↓ CSV Report</button>
          </div>
        </div>

        <h4 class="mb-1">Auto-Built Workout (${res.exercises.length} exercises)</h4>
        <div style="display:flex; flex-direction:column; gap:0.5rem;" class="mb-2">${exHtml}</div>

        <h4 class="mb-1">7-Day Schedule Preview</h4>
        <div style="display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:0.4rem;" class="mb-2">${weekHtml}</div>

        <h4 class="mb-1">Matched Rules (${res.total_rules_matched} / ${res.total_rules_evaluated})</h4>
        ${rulesHtml}

        <h4 class="mt-2 mb-1">Conflict Resolution Log</h4>
        ${conflictsHtml}
      `;

      document.getElementById("simPdfBtn").addEventListener("click", () => downloadSimExport("pdf"));
      document.getElementById("simCsvBtn").addEventListener("click", () => downloadSimExport("csv"));
      const saveBtn = document.getElementById("saveSimPlanBtn");
      if (saveBtn) {
        saveBtn.addEventListener("click", async () => {
          saveBtn.disabled = true;
          saveBtn.textContent = "Saving…";
          try {
            await window.apiFetch("/api/recommendations/save-simulation", {
              method: "POST",
              body: JSON.stringify(payload),
            });
            window.showToast("Saved! Redirecting to My Plan…");
            setTimeout(() => (window.location.href = "/recommendations"), 500);
          } catch (err) {
            saveBtn.disabled = false;
            saveBtn.textContent = "Save as My Workout Plan";
            window.showToast(err.message, true);
          }
        });
      }

      if (!silent) {
        window.showToast(`AI analyzed & built plan using ${res.total_rules_matched} matched rules!`);
      }
    } catch (err) {
      if (!silent) window.showToast(err.message, true);
    } finally {
      simBtn.disabled = false;
      simBtn.textContent = orig;
    }
  }

  simForm.addEventListener("submit", (e) => runSimulation(e, false));

  // Auto-analyze on any field change when toggle is checked
  function scheduleAutoAnalyze() {
    if (!autoToggle || !autoToggle.checked) return;
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => runSimulation(null, true), 420);
  }
  simForm.querySelectorAll("input, select").forEach((el) => {
    if (el === autoToggle) return;
    el.addEventListener("change", scheduleAutoAnalyze);
  });

  // Preset buttons
  document.querySelectorAll("[data-sim-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const preset = btn.getAttribute("data-sim-preset");
      simForm.querySelectorAll('input[type="checkbox"]').forEach((c) => {
        if (c !== autoToggle) c.checked = false;
      });
      if (preset === "knee") {
        simForm.sim_age.value = 34; simForm.sim_weight.value = 82; simForm.sim_height.value = 172;
        simForm.sim_goal.value = "Weight Loss"; simForm.sim_exp.value = "Beginner";
        simForm.sim_time.value = 25; simForm.sim_loc.value = "Home"; simForm.sim_focus.value = "Auto";
        simForm.querySelector('input[name="sim_lim"][value="Knee Pain"]').checked = true;
      } else if (preset === "express") {
        simForm.sim_age.value = 24; simForm.sim_weight.value = 70; simForm.sim_height.value = 178;
        simForm.sim_goal.value = "Muscle Gain"; simForm.sim_exp.value = "Intermediate";
        simForm.sim_time.value = 18; simForm.sim_loc.value = "Home"; simForm.sim_focus.value = "Upper Body";
        simForm.querySelector('input[name="sim_eq"][value="Dumbbells"]').checked = true;
      } else if (preset === "advanced") {
        simForm.sim_age.value = 27; simForm.sim_weight.value = 68; simForm.sim_height.value = 176;
        simForm.sim_goal.value = "Endurance"; simForm.sim_exp.value = "Advanced";
        simForm.sim_time.value = 55; simForm.sim_loc.value = "Gym"; simForm.sim_focus.value = "Auto";
        simForm.querySelector('input[name="sim_eq"][value="Kettlebell"]').checked = true;
        simForm.querySelector('input[name="sim_eq"][value="Jump Rope"]').checked = true;
      } else if (preset === "fallback") {
        simForm.sim_age.value = 30; simForm.sim_weight.value = 65; simForm.sim_height.value = 170;
        simForm.sim_goal.value = "Posture Rehabilitation"; simForm.sim_exp.value = "Beginner";
        simForm.sim_time.value = 25; simForm.sim_loc.value = "Home"; simForm.sim_focus.value = "Auto";
      }
      runSimulation(null, false);
    });
  });

  // Automatically generate an initial live plan on page load
  runSimulation(null, true);
})();
