/* Recommendations page: AI auto-build body plan, regenerate, details modal, quick log */

(function () {
  "use strict";

  const regenBtn = document.getElementById("regenerateBtn");
  const genBtn = document.getElementById("generateBtn");
  const autoBuildBtn = document.getElementById("autoBuildBtn");
  const focusSelect = document.getElementById("bodyFocusSelect");
  const banner = document.getElementById("aiProgressBanner");
  const progressText = document.getElementById("aiProgressText");

  const STEPS = [
    "Step 1/4: Analyzing your body metrics (BMI, BMR, TDEE, heart-rate zone)…",
    "Step 2/4: Evaluating 31 IF–THEN production rules & safety priorities…",
    "Step 3/4: Filtering exercises & balancing muscle-group focus…",
    "Step 4/4: Finalizing daily workout & 7-day weekly schedule…",
  ];

  async function triggerGeneration(endpoint, btn, busyLabel) {
    if (!btn) return;
    const orig = btn.textContent;
    btn.disabled = true;
    btn.textContent = busyLabel;
    if (banner && progressText) {
      banner.style.display = "flex";
      progressText.textContent = STEPS[0];
    }
    let stepIdx = 0;
    const timer = setInterval(() => {
      stepIdx = Math.min(STEPS.length - 1, stepIdx + 1);
      if (progressText) progressText.textContent = STEPS[stepIdx];
    }, 260);

    try {
      const bodyFocus = focusSelect ? focusSelect.value : "Auto";
      await window.apiFetch(endpoint, {
        method: "POST",
        body: JSON.stringify({ body_focus: bodyFocus }),
      });
      clearInterval(timer);
      if (progressText) progressText.textContent = "✓ AI body workout plan ready! Loading…";
      window.showToast("AI built your personalized body workout plan!");
      setTimeout(() => window.location.reload(), 420);
    } catch (err) {
      clearInterval(timer);
      if (banner) banner.style.display = "none";
      window.showToast(err.message, true);
      btn.disabled = false;
      btn.textContent = orig;
    }
  }

  if (autoBuildBtn) {
    autoBuildBtn.addEventListener("click", () =>
      triggerGeneration("/api/recommendations/auto-build", autoBuildBtn, "✦ Building for Your Body…")
    );
  }
  if (regenBtn) {
    regenBtn.addEventListener("click", () =>
      triggerGeneration("/api/recommendations/regenerate", regenBtn, "Regenerating…")
    );
  }
  if (genBtn) {
    genBtn.addEventListener("click", () =>
      triggerGeneration("/api/recommendations/generate", genBtn, "Running AI Engine…")
    );
  }

  document.querySelectorAll("[data-exercise-detail]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const ex = JSON.parse(btn.getAttribute("data-exercise-detail"));
      const modalTitle = document.getElementById("exModalTitle");
      const modalBody = document.getElementById("exModalBody");
      if (!modalTitle || !modalBody) return;

      const instructions = (ex.instructions || [])
        .map((step, i) => `<li><strong>Step ${i + 1}:</strong> ${window.escapeHtml(step)}</li>`)
        .join("");
      const rules = (ex.matched_rule_codes || [])
        .map((rc) => `<span class="badge badge-rule">${window.escapeHtml(rc)}</span>`)
        .join(" ");
      const contras = (ex.contraindications || []).length
        ? ex.contraindications.map((c) => `<span class="badge badge-red">${window.escapeHtml(c)}</span>`).join(" ")
        : '<span class="badge badge-green">No common contraindications</span>';

      modalTitle.textContent = ex.name;
      modalBody.innerHTML = `
        <div class="flex-wrap mb-2">
          <span class="badge badge-navy">${window.escapeHtml(ex.category)}</span>
          <span class="badge badge-green">${window.escapeHtml(ex.difficulty)}</span>
          <span class="badge badge-slate">${window.escapeHtml(ex.assigned_duration_min || ex.duration_min)} min</span>
          <span class="badge badge-slate">~${window.escapeHtml(ex.assigned_calories || ex.calories_per_session)} kcal</span>
          ${rules}
        </div>
        ${ex.why_recommended ? `<div class="alert alert-success mb-2"><div><strong>Rule Engine Rationale:</strong> ${window.escapeHtml(ex.why_recommended)}</div></div>` : ""}
        <p><strong>Prescription:</strong> ${window.escapeHtml(ex.sets_reps)} &nbsp;|&nbsp; <strong>Rest:</strong> ${window.escapeHtml(ex.rest_seconds)}s</p>
        <p><strong>Target Muscles:</strong> ${window.escapeHtml(ex.target_muscles)}</p>
        <p><strong>Equipment:</strong> ${window.escapeHtml((ex.equipment_required || ["None"]).join(", "))} &nbsp;|&nbsp; <strong>Location:</strong> ${window.escapeHtml(ex.location)}</p>
        <h4 class="mt-2">Step-by-Step Instructions</h4>
        <ol style="padding-left:1.25rem; color: var(--text-700); display:flex; flex-direction:column; gap:0.45rem;">${instructions}</ol>
        <div class="alert alert-warning mt-2"><div><strong>Safety Note:</strong> ${window.escapeHtml(ex.safety_notes)}</div></div>
        <div class="mt-2"><strong style="font-size:0.84rem;">Contraindications avoided by engine:</strong> <div class="flex-wrap mt-1">${contras}</div></div>
      `;
      window.openModal("exerciseModal");
    });
  });

  document.querySelectorAll("[data-log-exercise]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const payload = JSON.parse(btn.getAttribute("data-log-exercise"));
      btn.disabled = true;
      const orig = btn.textContent;
      btn.textContent = "Logging…";
      try {
        await window.apiFetch("/api/progress", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        btn.textContent = "Logged ✓";
        btn.classList.remove("btn-navy");
        btn.classList.add("btn-primary");
        window.showToast(`Logged "${payload.exercise_name}" to your progress dashboard!`);
      } catch (err) {
        btn.disabled = false;
        btn.textContent = orig;
        window.showToast(err.message, true);
      }
    });
  });

  document.querySelectorAll("[data-view-history]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-view-history");
      try {
        const res = await window.apiFetch(`/api/recommendations/${id}`);
        const rec = res.recommendation;
        const title = document.getElementById("historyModalTitle");
        const body = document.getElementById("historyModalBody");
        if (!title || !body) return;
        title.textContent = rec.plan_title;
        body.innerHTML = `
          <p class="text-muted" style="font-size:0.85rem;">Generated ${window.escapeHtml(rec.generated_at)} · Session <code>${window.escapeHtml(rec.session_id)}</code></p>
          <p>${window.escapeHtml(rec.plan_summary)}</p>
          <div class="flex-wrap mb-2">
            <span class="badge badge-green">${rec.estimated_duration_min} min</span>
            <span class="badge badge-navy">${rec.estimated_calories} kcal</span>
            <span class="badge badge-slate">${rec.matched_rules.length} matched rules</span>
          </div>
          <h4>Exercises</h4>
          <ul style="padding-left:1.2rem; margin:0.4rem 0 1rem;">
            ${rec.exercises.map((e) => `<li><strong>${window.escapeHtml(e.name)}</strong> (${e.assigned_duration_min} min) — <code>${window.escapeHtml(e.matched_rule_codes.join(", "))}</code></li>`).join("")}
          </ul>
          <h4>Fired Rules</h4>
          <div class="flex-wrap">
            ${rec.matched_rules.map((r) => `<span class="badge badge-rule">${window.escapeHtml(r.rule_code)} P=${r.priority}</span>`).join("")}
          </div>
        `;
        window.openModal("historyModal");
      } catch (err) {
        window.showToast(err.message, true);
      }
    });
  });
})();
