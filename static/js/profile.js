/* Fitness Profile form: real-time BMI calculator, mutual exclusion, Gym preset, API save */

(function () {
  "use strict";

  const form = document.getElementById("profileForm");
  if (!form) return;

  const weightEl = document.getElementById("weight_kg");
  const heightEl = document.getElementById("height_cm");
  const bmiNum = document.getElementById("bmiValue");
  const bmiCat = document.getElementById("bmiCategory");
  const bmiMarker = document.getElementById("bmiMarker");
  const locationEl = document.getElementById("workout_location");
  const errorBox = document.getElementById("profileErrors");
  const submitBtn = document.getElementById("saveProfileBtn");

  function updateBmi() {
    const w = parseFloat(weightEl.value);
    const h = parseFloat(heightEl.value);
    if (!w || !h || w < 25 || h < 100) {
      bmiNum.textContent = "—";
      bmiCat.textContent = "Enter height & weight";
      return;
    }
    const hm = h / 100;
    const bmi = Math.round((w / (hm * hm)) * 10) / 10;
    let cat = "Normal";
    let color = "#34d399";
    if (bmi < 18.5) {
      cat = "Underweight";
      color = "#38bdf8";
    } else if (bmi < 25) {
      cat = "Normal Weight";
      color = "#34d399";
    } else if (bmi < 30) {
      cat = "Overweight";
      color = "#fbbf24";
    } else {
      cat = "Obese (Joint-Safe Mode Eligible)";
      color = "#f87171";
    }
    bmiNum.textContent = bmi.toFixed(1);
    bmiNum.style.color = color;
    bmiCat.textContent = cat;
    const pct = Math.max(2, Math.min(97, ((bmi - 15) / 25) * 100));
    if (bmiMarker) bmiMarker.style.left = pct + "%";
  }

  function wireNoneMutualExclusion(name) {
    const inputs = Array.from(form.querySelectorAll(`input[name="${name}"]`));
    const noneInput = inputs.find((i) => i.value === "None");
    if (!noneInput) return;

    inputs.forEach((inp) => {
      inp.addEventListener("change", () => {
        if (inp === noneInput && noneInput.checked) {
          inputs.forEach((other) => {
            if (other !== noneInput) other.checked = false;
          });
        } else if (inp !== noneInput && inp.checked) {
          noneInput.checked = false;
        }
        if (!inputs.some((i) => i.checked)) {
          noneInput.checked = true;
        }
      });
    });
  }

  wireNoneMutualExclusion("equipment");
  wireNoneMutualExclusion("limitations");

  // Helpful preset when switching to Gym and only "None" is selected
  if (locationEl) {
    locationEl.addEventListener("change", () => {
      const checked = Array.from(form.querySelectorAll('input[name="equipment"]:checked')).map((i) => i.value);
      if (locationEl.value === "Gym" && checked.length === 1 && checked[0] === "None") {
        ["Dumbbells", "Barbell", "Gym Machines", "Pull-up Bar"].forEach((val) => {
          const box = form.querySelector(`input[name="equipment"][value="${val}"]`);
          if (box) box.checked = true;
        });
        const noneBox = form.querySelector('input[name="equipment"][value="None"]');
        if (noneBox) noneBox.checked = false;
        window.showToast("Pre-selected standard Gym equipment — adjust anytime!");
      }
    });
  }

  if (weightEl && heightEl) {
    weightEl.addEventListener("input", updateBmi);
    heightEl.addEventListener("input", updateBmi);
    updateBmi();
  }

  function collectPayload() {
    const getChecked = (name) =>
      Array.from(form.querySelectorAll(`input[name="${name}"]:checked`)).map((el) => el.value);

    return {
      age: Number(form.age.value),
      gender: form.gender.value,
      weight_kg: Number(form.weight_kg.value),
      height_cm: Number(form.height_cm.value),
      fitness_goal: form.fitness_goal.value,
      experience_level: form.experience_level.value,
      available_time_min: Number(form.available_time_min.value),
      workout_location: form.workout_location.value,
      days_per_week: Number(form.days_per_week.value),
      equipment: getChecked("equipment"),
      limitations: getChecked("limitations"),
      preferences: getChecked("preferences"),
      generate_plan: true,
    };
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (errorBox) errorBox.style.display = "none";

    const payload = collectPayload();
    const origText = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = "Saving & Running Rule Engine…";

    try {
      await window.apiFetch("/api/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      window.showToast("Profile saved & personalized workout plan generated!");
      setTimeout(() => {
        window.location.href = "/recommendations";
      }, 650);
    } catch (err) {
      if (errorBox) {
        errorBox.textContent = err.message;
        errorBox.style.display = "flex";
      }
      window.showToast(err.message, true);
      submitBtn.disabled = false;
      submitBtn.textContent = origText;
    }
  });
})();
