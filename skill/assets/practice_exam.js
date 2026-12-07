(function () {
  "use strict";

  var meta = document.body.dataset || {};
  var courseCode = meta.course || document.title || "Course";
  var examType = meta.exam || "practice-exam";
  var blueprintPath = meta.blueprint || ("Courses/" + courseCode + "/Generated/tutor_blueprint.md");
  var durationMins = parseInt(meta.duration || "120", 10);
  if (!isFinite(durationMins) || durationMins <= 0) durationMins = 120;
  var STORAGE_KEY = "nc-exam:" + courseCode + ":" + examType;

  // ---------- Toast & clipboard helpers ----------
  var toastEl = document.getElementById("ncToast");
  var toastTimer = null;
  function showToast(msg) {
    if (!toastEl) {
      toastEl = document.createElement("div");
      toastEl.id = "ncToast";
      toastEl.className = "nc-toast";
      document.body.appendChild(toastEl);
    }
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.classList.remove("show"); }, 2600);
  }
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () {
        return fallbackCopy(text);
      });
    }
    return Promise.resolve(fallbackCopy(text));
  }
  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
    return ok;
  }

  function makeActivatable(el, handler) {
    if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "0");
    if (!el.hasAttribute("role")) el.setAttribute("role", "button");
    el.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        handler(e);
      }
    });
  }

  // ---------- Reading progress bar ----------
  var pb = document.querySelector(".reading-progress");
  if (pb) {
    window.addEventListener("scroll", function () {
      var h = document.documentElement;
      var denom = h.scrollHeight - h.clientHeight;
      var scrolled = denom > 0 ? h.scrollTop / denom : 0;
      pb.style.width = Math.max(0, Math.min(100, scrolled * 100)) + "%";
    }, { passive: true });
  }

  // ---------- Countdown Timer ----------
  var remainingSec = durationMins * 60;
  var timerId = null;
  var timerBox = document.getElementById("examTimer");
  var timerDisplay = document.getElementById("timerDisplay");
  var timerToggle = document.getElementById("timerToggle");
  var timerReset = document.getElementById("timerReset");

  function formatTime(sec) {
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    var pad = function (n) { return n < 10 ? "0" + n : String(n); };
    return (h > 0 ? h + ":" : "") + pad(m) + ":" + pad(s);
  }
  function updateTimerUI() {
    if (timerDisplay) timerDisplay.textContent = formatTime(remainingSec);
    if (timerBox) {
      timerBox.classList.toggle("warn", remainingSec <= 900 && remainingSec > 300);
      timerBox.classList.toggle("danger", remainingSec <= 300);
    }
  }
  if (timerToggle) {
    timerToggle.addEventListener("click", function () {
      if (timerId) {
        clearInterval(timerId);
        timerId = null;
        timerToggle.textContent = "Start";
      } else {
        timerToggle.textContent = "Pause";
        timerId = setInterval(function () {
          if (remainingSec > 0) {
            remainingSec--;
            updateTimerUI();
          } else {
            clearInterval(timerId);
            timerId = null;
            timerToggle.textContent = "Done";
            showToast("Time is up!");
          }
        }, 1000);
      }
    });
  }
  if (timerReset) {
    timerReset.addEventListener("click", function () {
      clearInterval(timerId);
      timerId = null;
      remainingSec = durationMins * 60;
      if (timerToggle) timerToggle.textContent = "Start";
      updateTimerUI();
    });
  }
  updateTimerUI();

  // ---------- Persistence ----------
  var savedAnswers = {};
  try {
    var raw = localStorage.getItem(STORAGE_KEY);
    if (raw) savedAnswers = JSON.parse(raw) || {};
  } catch (e) {}
  function persistAnswers() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(savedAnswers)); } catch (e) {}
  }

  // ---------- MCQ Interactivity ----------
  function extractLetter(li) {
    if (li.dataset && li.dataset.letter) return li.dataset.letter.toLowerCase();
    var m = li.textContent.trim().match(/^\(?([a-eA-E])[).]\s*/);
    return m ? m[1].toLowerCase() : "";
  }

  var totalQ = 0, answered = 0, correct = 0;
  var scoreEl = document.querySelector(".score-tracker");
  function updateScore() {
    if (scoreEl) {
      scoreEl.textContent = correct + " / " + answered + " correct (" + totalQ + " total)";
    }
  }

  var qIndex = 0;
  document.querySelectorAll(".question[data-answer]").forEach(function (q) {
    totalQ++;
    var qId = q.id || ("eq-" + (++qIndex));
    var opts = q.querySelector(".options");
    if (!opts) return;
    opts.classList.add("interactive");
    var items = opts.querySelectorAll("li");
    var correctLetter = (q.dataset.answer || "").trim().toLowerCase();
    var feedbackEl = q.querySelector(".mcq-feedback");
    var stemEl = q.querySelector(".q-stem") || q.querySelector("p");
    var stemText = stemEl ? stemEl.textContent.replace(/\s+/g, " ").trim() : qId;
    var topic = q.dataset.topic || "";

    function choose(li, persist) {
      if (q.dataset.done === "1") return;
      q.dataset.done = "1";
      answered++;
      var chosen = extractLetter(li);
      var isCorrect = chosen === correctLetter;
      if (isCorrect) correct++;
      q.dataset.result = isCorrect ? "correct" : "wrong";
      li.classList.add(isCorrect ? "correct" : "incorrect");

      var rightText = "";
      items.forEach(function (o) {
        o.classList.add("locked");
        if (extractLetter(o) === correctLetter) {
          o.classList.add("correct");
          rightText = o.textContent.replace(/\s+/g, " ").trim();
        }
      });
      if (feedbackEl) {
        feedbackEl.classList.add("show");
        if (!isCorrect) feedbackEl.classList.add("wrong");
      }
      if (persist) {
        savedAnswers[qId] = {
          chosen: chosen,
          chosenText: li.textContent.replace(/\s+/g, " ").trim(),
          right: correctLetter,
          rightText: rightText,
          correct: isCorrect,
          topic: topic,
          stem: stemText
        };
        persistAnswers();
      }
      updateScore();
    }

    items.forEach(function (li) {
      li.addEventListener("click", function () { choose(li, true); });
      makeActivatable(li, function () { choose(li, true); });
    });

    if (savedAnswers[qId]) {
      items.forEach(function (li) {
        if (extractLetter(li) === savedAnswers[qId].chosen) choose(li, false);
      });
    }
  });
  updateScore();

  // ---------- Missed-Only Filter ----------
  var missedOnly = false;
  var filterBtn = document.getElementById("ncFilterMissed");
  if (filterBtn) {
    filterBtn.addEventListener("click", function () {
      missedOnly = !missedOnly;
      filterBtn.textContent = missedOnly ? "Show All" : "Missed Only";
      document.querySelectorAll(".question[data-answer]").forEach(function (q) {
        q.classList.toggle("hidden-by-filter", missedOnly && q.dataset.result !== "wrong");
      });
    });
  }

  // ---------- Answer Key Gate ----------
  document.querySelectorAll(".answer-section-gate .gate-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var gate = btn.closest(".answer-section-gate");
      var hidden = gate ? gate.nextElementSibling : null;
      if (hidden && hidden.classList.contains("answer-section-hidden")) {
        hidden.classList.add("visible");
        gate.style.display = "none";
      }
    });
  });

  // ---------- Part B Reveal-Answer Cards ----------
  document.querySelectorAll(".reveal-answer").forEach(function (r) {
    function show() {
      if (r.classList.contains("shown")) return;
      r.classList.add("shown");
    }
    r.addEventListener("click", show);
    makeActivatable(r, show);
  });

  // ---------- Socratic Tutor Export ----------
  var copyBtn = document.getElementById("ncCopyTutor");
  if (copyBtn) {
    copyBtn.addEventListener("click", function () {
      var missed = [];
      var topics = {};
      Object.keys(savedAnswers).forEach(function (k) {
        var a = savedAnswers[k];
        if (!a.correct) {
          missed.push("- " + (a.topic ? "[" + a.topic + "] " : "") + a.stem + " -> chose: " + a.chosenText + " | correct: " + a.rightText);
          if (a.topic) topics[a.topic] = (topics[a.topic] || 0) + 1;
        }
      });
      var weakList = Object.keys(topics).sort(function (a, b) { return topics[b] - topics[a]; });
      var lines = [
        "resume from:",
        "Course: " + courseCode + " (" + examType + " practice exam)",
        "Source blueprint: " + blueprintPath,
        "Practice exam score so far: " + correct + " / " + answered + " (" + totalQ + " total MCQs)",
        "Weak topics from missed MCQs: " + (weakList.length ? weakList.join(", ") : "None tagged yet"),
        "",
        "Missed questions:"
      ].concat(missed.length ? missed : ["- No missed MCQs recorded yet."]).concat([
        "",
        "Instructions: Drill me using Socratic questioning on the missed concepts above, grounded in " + blueprintPath + "."
      ]);
      copyText(lines.join("\n")).then(function (ok) {
        showToast(ok ? "Copied Socratic Tutor 'resume from:' block!" : "Could not access clipboard.");
      });
    });
  }

  // ---------- Reset Exam ----------
  var resetBtn = document.getElementById("ncResetExam");
  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      if (!window.confirm("Reset all answers on this practice exam?")) return;
      try { localStorage.removeItem(STORAGE_KEY); } catch (e) {}
      window.location.reload();
    });
  }

  // ---------- Dark Mode ----------
  var darkBtn = document.getElementById("darkToggle");
  var darkIcon = document.getElementById("darkIcon");
  var darkLabel = document.getElementById("darkLabel");
  function setDark(on) {
    document.body.classList.toggle("dark", on);
    if (darkIcon) darkIcon.innerHTML = on ? "&#9788;" : "&#9789;";
    if (darkLabel) darkLabel.textContent = on ? "Light" : "Dark";
    try { localStorage.setItem("study-dark-mode", on ? "1" : "0"); } catch (e) {}
  }
  try {
    if (localStorage.getItem("study-dark-mode") === "1") setDark(true);
  } catch (e) {}
  if (darkBtn) {
    darkBtn.addEventListener("click", function () {
      setDark(!document.body.classList.contains("dark"));
    });
  }
})();
