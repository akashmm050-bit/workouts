/* Dashboard, Weekly Schedule completion toggle, and Progress logger */

(function () {
  "use strict";

  // Complete schedule day button
  document.querySelectorAll("[data-complete-day]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const day = btn.getAttribute("data-complete-day");
      const workoutDate = btn.getAttribute("data-date");
      btn.disabled = true;
      const orig = btn.textContent;
      btn.textContent = "Saving…";
      try {
        const res = await window.apiFetch("/api/schedule/complete-day", {
          method: "POST",
          body: JSON.stringify({ day, workout_date: workoutDate }),
        });
        window.showToast(res.message);
        setTimeout(() => window.location.reload(), 450);
      } catch (err) {
        window.showToast(err.message, true);
        btn.disabled = false;
        btn.textContent = orig;
      }
    });
  });

  // Quick workout progress logger (Dashboard & Progress page)
  const logForm = document.getElementById("progressForm");
  if (logForm) {
    const exSelect = document.getElementById("logExercisePreset");
    if (exSelect) {
      exSelect.addEventListener("change", () => {
        const opt = exSelect.selectedOptions[0];
        if (!opt || !opt.value) return;
        logForm.exercise_name.value = opt.value;
        logForm.category.value = opt.getAttribute("data-cat") || "Cardio";
        logForm.duration_min.value = opt.getAttribute("data-dur") || 15;
        logForm.calories_burned.value = opt.getAttribute("data-cal") || 100;
        logForm.difficulty_completed.value = opt.getAttribute("data-diff") || "Beginner";
      });
    }

    logForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = logForm.querySelector('button[type="submit"]');
      const orig = submitBtn.textContent;
      submitBtn.disabled = true;
      submitBtn.textContent = "Logging…";

      try {
        await window.apiFetch("/api/progress", {
          method: "POST",
          body: JSON.stringify({
            exercise_name: logForm.exercise_name.value.trim(),
            category: logForm.category.value,
            workout_date: logForm.workout_date.value,
            duration_min: Number(logForm.duration_min.value),
            calories_burned: Number(logForm.calories_burned.value),
            difficulty_completed: logForm.difficulty_completed.value,
            status: logForm.status.value,
            notes: logForm.notes.value.trim(),
          }),
        });
        window.showToast("Workout logged successfully!");
        setTimeout(() => window.location.reload(), 450);
      } catch (err) {
        window.showToast(err.message, true);
        submitBtn.disabled = false;
        submitBtn.textContent = orig;
      }
    });
  }

  // Delete progress log entry
  document.querySelectorAll("[data-delete-log]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-delete-log");
      if (!confirm("Delete this workout log entry?")) return;
      try {
        await window.apiFetch(`/api/progress/${id}`, { method: "DELETE" });
        const row = btn.closest("tr");
        if (row) row.remove();
        window.showToast("Workout log removed.");
      } catch (err) {
        window.showToast(err.message, true);
      }
    });
  });

  // Progress page history filter
  const histFilter = document.getElementById("progressCategoryFilter");
  if (histFilter) {
    histFilter.addEventListener("change", () => {
      const val = histFilter.value;
      document.querySelectorAll("[data-log-row]").forEach((tr) => {
        tr.style.display = val === "All" || tr.getAttribute("data-category") === val ? "" : "none";
      });
    });
  }
})();
