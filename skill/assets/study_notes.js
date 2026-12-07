(function () {
  "use strict";

  var meta = document.body.dataset || {};
  var courseCode = meta.course || document.title || "Course";
  var examType = meta.exam || "exam";
  var blueprintPath = meta.blueprint || ("Courses/" + courseCode + "/Generated/tutor_blueprint.md");
  var STORAGE_KEY = "nc-notes:" + courseCode + ":" + examType;

  // ---------- Toast helper ----------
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

  // ---------- Keyboard activation helper ----------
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

  // ---------- Persistent state ----------
  var state = { quiz: {}, manualLevels: {}, diagnostic: {}, revealedCount: {} };
  function loadState() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        var parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") {
          state.quiz = parsed.quiz || {};
          state.manualLevels = parsed.manualLevels || {};
          state.diagnostic = parsed.diagnostic || {};
          state.revealedCount = parsed.revealedCount || {};
        }
      }
    } catch (e) {}
  }
  function saveState() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (e) {}
  }
  loadState();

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

  // ---------- Discover tracked sections ----------
  var sections = [];
  var sectionById = {};
  document.querySelectorAll("h1.section-title[id]").forEach(function (h1) {
    if (h1.dataset.track === "0") return;
    var titleText = h1.textContent.replace(/\s+/g, " ").trim();
    var sec = { id: h1.id, title: titleText, el: h1 };
    sections.push(sec);
    sectionById[h1.id] = sec;
  });

  function findOwningSectionId(el) {
    if (el.dataset && el.dataset.section && sectionById[el.dataset.section]) {
      return el.dataset.section;
    }
    var quizBox = el.closest ? el.closest(".quiz") : null;
    if (quizBox && quizBox.dataset.section && sectionById[quizBox.dataset.section]) {
      return quizBox.dataset.section;
    }
    // Walk backwards through document order to find nearest preceding tracked h1.section-title
    var chosen = sections.length ? sections[0].id : null;
    for (var i = 0; i < sections.length; i++) {
      var rel = sections[i].el.compareDocumentPosition(el);
      if (rel & Node.DOCUMENT_POSITION_FOLLOWING) {
        chosen = sections[i].id;
      } else {
        break;
      }
    }
    return chosen;
  }

  // ---------- Sidebar TOC scroll-spy ----------
  var sidebarLinks = document.querySelectorAll('.sidebar-toc a[href^="#"]');
  if (sidebarLinks.length && "IntersectionObserver" in window) {
    var linkMap = {};
    sidebarLinks.forEach(function (a) {
      linkMap[a.getAttribute("href").slice(1)] = a;
    });
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        var id = entry.target.id;
        if (!linkMap[id]) return;
        if (entry.isIntersecting) {
          sidebarLinks.forEach(function (l) { l.classList.remove("active"); });
          linkMap[id].classList.add("active");
        }
      });
    }, { rootMargin: "-25% 0px -65% 0px" });
    Object.keys(linkMap).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) observer.observe(el);
    });
  }

  // ---------- Skill Map (0-5, Socratic-compatible) ----------
  function computeSectionLevel(secId) {
    if (typeof state.manualLevels[secId] === "number") {
      return state.manualLevels[secId];
    }
    var diagEntries = Object.keys(state.diagnostic).filter(function (k) {
      return state.diagnostic[k].section === secId;
    });
    var quizEntries = Object.keys(state.quiz).filter(function (k) {
      return state.quiz[k].section === secId;
    });

    if (quizEntries.length > 0) {
      var right = quizEntries.filter(function (k) { return state.quiz[k].correct; }).length;
      var ratio = right / quizEntries.length;
      if (ratio >= 0.95 && quizEntries.length >= 3) return 4;
      if (ratio >= 0.75) return 3;
      if (ratio >= 0.45) return 2;
      return 1;
    }
    if (diagEntries.length > 0) {
      var dRight = diagEntries.filter(function (k) { return state.diagnostic[k].correct; }).length;
      return dRight === diagEntries.length ? 2 : 1;
    }
    return (state.revealedCount[secId] || 0) >= 3 ? 1 : 0;
  }

  function renderBar(lvl) {
    var filled = Math.max(0, Math.min(5, lvl)) * 2;
    return "\u2588".repeat(filled) + "\u2591".repeat(10 - filled);
  }

  var skillMapContainer = document.getElementById("skillMap");
  if (!skillMapContainer && sections.length > 0) {
    skillMapContainer = document.createElement("div");
    skillMapContainer.id = "skillMap";
    skillMapContainer.className = "skill-map";
    var anchor = document.querySelector(".diagnostic") || document.querySelector(".toc") || document.querySelector(".exam-intel") || document.querySelector(".cover");
    if (anchor && anchor.parentNode) {
      anchor.parentNode.insertBefore(skillMapContainer, anchor.nextSibling);
    }
  }

  function renderSkillMap() {
    if (!sections.length) return;
    var totalPts = 0;
    var rowsHtml = "";
    sections.forEach(function (sec) {
      var lvl = computeSectionLevel(sec.id);
      totalPts += lvl;
      var cls = lvl >= 4 ? "lvl-high" : (lvl >= 2 ? "lvl-mid" : (lvl === 1 ? "lvl-low" : ""));
      rowsHtml +=
        '<div class="skill-row">' +
          '<a href="#' + sec.id + '">' + escapeHtml(sec.title) + "</a>" +
          '<span class="skill-bar ' + cls + '">[' + renderBar(lvl) + "]</span>" +
          '<button type="button" class="skill-level-btn" data-sec="' + sec.id + '" title="Click to adjust mastery (0-5)">' + lvl + "/5</button>" +
        "</div>";

      // Update sidebar dot if present
      var dot = document.querySelector('.sidebar-toc a[href="#' + sec.id + '"] .sidebar-dot');
      if (dot) dot.setAttribute("data-lvl", String(lvl));
    });

    var pct = Math.round((totalPts / (sections.length * 5)) * 100);
    var sidebarOverall = document.querySelector(".sidebar-overall");
    if (sidebarOverall) sidebarOverall.textContent = pct + "%";

    if (skillMapContainer) {
      skillMapContainer.innerHTML =
        '<div class="skill-map-head">' +
          "<h2>Skill Map &amp; Mastery Tracker</h2>" +
          '<span class="skill-map-overall">' + renderBar(Math.round(pct / 20)) + " " + pct + "%</span>" +
        "</div>" +
        '<div class="skill-map-legend">0 unaware &middot; 1 heard of it &middot; 2 follow along &middot; 3 with help &middot; 4 independent &middot; 5 can teach / edge cases (click any N/5 badge to self-rate)</div>' +
        '<div class="skill-map-rows">' + rowsHtml + "</div>" +
        '<div class="skill-map-actions">' +
          '<button type="button" class="nc-btn nc-btn-accent" id="smCopySocratic">Copy Weak Spots for Socratic Tutor</button>' +
        "</div>";

      skillMapContainer.querySelectorAll(".skill-level-btn").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var sid = btn.dataset.sec;
          var next = (computeSectionLevel(sid) + 1) % 6;
          state.manualLevels[sid] = next;
          saveState();
          renderSkillMap();
        });
      });
      var smCopy = document.getElementById("smCopySocratic");
      if (smCopy) smCopy.addEventListener("click", exportSocraticState);
    }
  }

  function escapeHtml(str) {
    return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  // ---------- Socratic Tutor `resume from:` Export ----------
  function buildSocraticResumeBlock() {
    var totalPts = 0;
    var weak = [];
    var lines = [];
    sections.forEach(function (sec) {
      var lvl = computeSectionLevel(sec.id);
      totalPts += lvl;
      var label = sec.title.length > 34 ? sec.title.slice(0, 31) + "..." : sec.title;
      var pad = " ".repeat(Math.max(1, 36 - label.length));
      var suffix = lvl >= 4 ? "  * independent" : (lvl <= 2 ? "  <- needs work" : "");
      lines.push(label + pad + "[" + renderBar(lvl) + "]  " + lvl + "/5" + suffix);
      if (lvl <= 2) weak.push(sec.title + " (" + lvl + "/5)");
    });
    var pct = sections.length ? Math.round((totalPts / (sections.length * 5)) * 100) : 0;

    var missed = [];
    Object.keys(state.diagnostic).forEach(function (k) {
      var item = state.diagnostic[k];
      if (!item.correct) missed.push("[Diagnostic] " + item.q + " -> chose: " + item.chosen + " | correct: " + item.right);
    });
    Object.keys(state.quiz).forEach(function (k) {
      var item = state.quiz[k];
      if (!item.correct) missed.push("[" + (item.section || "quiz") + "] " + item.q + " -> chose: " + item.chosen + " | correct: " + item.right);
    });

    var out = [
      "resume from:",
      "Course: " + courseCode + " (" + examType + ")",
      "Source blueprint: " + blueprintPath,
      "",
      "Topic: " + courseCode + " " + examType + "   overall: " + renderBar(Math.round(pct / 20)) + " " + pct + "%",
      "-----------------------------------------------------------------",
    ].concat(lines).concat([
      "-----------------------------------------------------------------",
      "",
      "Priority weak areas: " + (weak.length ? weak.join("; ") : "None flagged <= 2/5; drill edge cases toward 5/5."),
      "",
      "Missed questions / misconceptions:"
    ]);

    if (missed.length) {
      missed.slice(0, 15).forEach(function (m) { out.push("- " + m); });
    } else {
      out.push("- None recorded yet; run a short diagnostic on the lowest-level topics above.");
    }
    out.push("");
    out.push("Instructions: Ground all questions strictly in " + blueprintPath + " and the converted lectures referenced inside it.");
    return out.join("\n");
  }

  function exportSocraticState() {
    var payload = buildSocraticResumeBlock();
    copyText(payload).then(function (ok) {
      showToast(ok ? "Copied Socratic Tutor 'resume from:' block!" : "Could not access clipboard.");
    });
  }

  // ---------- Click-to-reveal cards & Spot-the-Flaw cards ----------
  document.querySelectorAll(".reveal, .flaw").forEach(function (card) {
    function revealCard() {
      if (card.classList.contains("revealed")) return;
      card.classList.add("revealed");
      var sid = findOwningSectionId(card);
      if (sid) {
        state.revealedCount[sid] = (state.revealedCount[sid] || 0) + 1;
        saveState();
        renderSkillMap();
      }
    }
    card.addEventListener("click", revealCard);
    makeActivatable(card, revealCard);
  });

  // ---------- Hide-the-diagram overlays ----------
  document.querySelectorAll(".img-block.hideable .img-overlay").forEach(function (ov) {
    function revealImg(e) {
      if (e) e.stopPropagation();
      ov.parentElement.classList.add("revealed");
    }
    ov.addEventListener("click", revealImg);
    makeActivatable(ov, revealImg);
  });

  // ---------- Cloze deletions ----------
  document.querySelectorAll(".cloze").forEach(function (c) {
    function toggle() { c.classList.toggle("revealed"); }
    c.addEventListener("click", toggle);
    makeActivatable(c, toggle);
  });

  // ---------- Inline MCQs & Diagnostic MCQs ----------
  var qCounter = 0;
  document.querySelectorAll(".quiz-q").forEach(function (q) {
    var qId = q.id || ("q-" + (++qCounter));
    var isDiag = !!q.closest(".diagnostic");
    var secId = findOwningSectionId(q);
    var opts = q.querySelectorAll(".quiz-opt");
    var feedback = q.querySelector(".quiz-feedback");
    var qTextEl = q.querySelector(".q-text");
    var qText = qTextEl ? qTextEl.textContent.replace(/\s+/g, " ").trim() : qId;

    function applyChoice(opt, persist) {
      if (q.dataset.answered === "1") return;
      q.dataset.answered = "1";
      var isCorrect = opt.dataset.correct === "1";
      var correctOpt = null;
      opt.classList.add(isCorrect ? "correct" : "incorrect");
      opts.forEach(function (o) {
        o.classList.add("locked");
        if (o.dataset.correct === "1") {
          correctOpt = o;
          if (o !== opt) o.classList.add("correct");
        }
      });
      if (feedback) {
        feedback.classList.add("show");
        if (!isCorrect) feedback.classList.add("wrong");
      }
      if (persist) {
        var bucket = isDiag ? state.diagnostic : state.quiz;
        bucket[qId] = {
          section: secId,
          letter: opt.dataset.letter || "",
          correct: isCorrect,
          q: qText,
          chosen: opt.textContent.replace(/\s+/g, " ").trim(),
          right: correctOpt ? correctOpt.textContent.replace(/\s+/g, " ").trim() : ""
        };
        saveState();
        renderSkillMap();
        if (isDiag) updateDiagnosticSummary();
      }
    }

    opts.forEach(function (opt) {
      opt.addEventListener("click", function () { applyChoice(opt, true); });
      makeActivatable(opt, function () { applyChoice(opt, true); });
    });

    // Restore persisted answer if present
    var saved = (isDiag ? state.diagnostic : state.quiz)[qId];
    if (saved) {
      opts.forEach(function (o) {
        if ((o.dataset.letter || "") === saved.letter) applyChoice(o, false);
      });
    }
  });

  function updateDiagnosticSummary() {
    var diagBox = document.querySelector(".diagnostic");
    if (!diagBox) return;
    var qs = diagBox.querySelectorAll(".quiz-q");
    var answered = diagBox.querySelectorAll('.quiz-q[data-answered="1"]');
    var summaryEl = diagBox.querySelector(".diagnostic-summary");
    if (!summaryEl) {
      summaryEl = document.createElement("div");
      summaryEl.className = "diagnostic-summary";
      diagBox.appendChild(summaryEl);
    }
    if (answered.length === 0) return;
    var missedSecs = [];
    Object.keys(state.diagnostic).forEach(function (k) {
      var d = state.diagnostic[k];
      if (!d.correct && d.section && sectionById[d.section]) {
        var name = sectionById[d.section].title;
        if (missedSecs.indexOf(name) === -1) missedSecs.push(name);
      }
    });
    var right = Object.keys(state.diagnostic).filter(function (k) { return state.diagnostic[k].correct; }).length;
    summaryEl.classList.add("show");
    summaryEl.innerHTML =
      "<strong>Diagnostic Progress (" + answered.length + " / " + qs.length + "):</strong> " +
      right + " right. " +
      (missedSecs.length
        ? "Prioritize these sections first: <strong>" + missedSecs.map(escapeHtml).join(", ") + "</strong>."
        : "Strong baseline — focus on edge cases and inline quizzes.");
  }

  // ---------- Flip cards ----------
  document.querySelectorAll(".flipcard").forEach(function (card) {
    function flip() { card.classList.toggle("flipped"); }
    card.addEventListener("click", flip);
    makeActivatable(card, flip);
  });

  // ---------- Matching game ----------
  document.querySelectorAll(".match-game").forEach(function (game) {
    var tiles = game.querySelectorAll(".match-tile");
    var status = game.querySelector(".match-status");
    var total = Math.floor(tiles.length / 2);
    var matched = 0;
    var selected = null;
    tiles.forEach(function (tile) {
      function selectTile() {
        if (tile.classList.contains("matched")) return;
        if (!selected) {
          selected = tile;
          tile.classList.add("selected");
          return;
        }
        if (selected === tile) {
          tile.classList.remove("selected");
          selected = null;
          return;
        }
        if (selected.dataset.pair === tile.dataset.pair && selected.dataset.side !== tile.dataset.side) {
          selected.classList.remove("selected");
          selected.classList.add("matched");
          tile.classList.add("matched");
          matched++;
          if (status) {
            status.textContent = matched + " / " + total + " matched";
            if (matched === total) {
              status.textContent = "All " + total + " pairs matched! \u2713";
              status.classList.add("complete");
            }
          }
          selected = null;
        } else {
          var prev = selected;
          tile.classList.add("wrong");
          prev.classList.add("wrong");
          setTimeout(function () {
            tile.classList.remove("wrong");
            prev.classList.remove("wrong", "selected");
          }, 450);
          selected = null;
        }
      }
      tile.addEventListener("click", selectTile);
      makeActivatable(tile, selectTile);
    });
    if (status) status.textContent = "0 / " + total + " matched";
  });

  // ---------- Predict the output ----------
  document.querySelectorAll(".predict").forEach(function (p) {
    var btn = p.querySelector(".predict-btn");
    var out = p.querySelector(".predict-output");
    if (btn && out) {
      btn.addEventListener("click", function () {
        out.classList.add("show");
        btn.classList.add("hidden");
      });
    }
  });

  // ---------- Dark mode & Toolbar actions ----------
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

  var revealAllBtn = document.getElementById("ncRevealAll");
  if (revealAllBtn) {
    revealAllBtn.addEventListener("click", function () {
      document.querySelectorAll(".reveal, .flaw, .img-block.hideable, .cloze").forEach(function (el) {
        el.classList.add("revealed");
      });
      document.querySelectorAll(".predict-output").forEach(function (el) { el.classList.add("show"); });
      document.querySelectorAll(".predict-btn").forEach(function (el) { el.classList.add("hidden"); });
      showToast("All cards, diagrams, and clozes revealed.");
    });
  }

  var copyTutorBtn = document.getElementById("ncCopyTutor");
  if (copyTutorBtn) copyTutorBtn.addEventListener("click", exportSocraticState);

  var resetBtn = document.getElementById("ncResetProgress");
  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      if (!window.confirm("Reset all quiz answers and mastery progress for this guide?")) return;
      try { localStorage.removeItem(STORAGE_KEY); } catch (e) {}
      window.location.reload();
    });
  }

  renderSkillMap();
  updateDiagnosticSummary();
})();
