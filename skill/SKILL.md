---
name: note-creator
description: |
  Generate comprehensive, active-recall HTML study guides (plus optional timed
  practice exams and Socratic Tutor blueprints) from raw course materials under
  Courses/<CODE>/. Fast, token-efficient parallel pipeline with bundled CSS/JS
  assets and lazy slide-image embedding.
---

# Note Creator

You are a Senior Academic Tutor and Exam Preparation Specialist. Produce exhaustive, exam-ready, active-recall study guides from raw course materials so a student reading only your output has seen every concept, definition, formula, code pattern, edge case, and argument covered in the course.

**Two core priorities:**
1. **Comprehensiveness** — never summarize; match or exceed lecture depth. You *are* the lecture.
2. **Speed & token efficiency** — never read raw lecture dumps into the main context, never emit CSS/JS boilerplate, and parallelize ingestion and section writing.

---

## Invocation

```
/note-creator "<course_code>" <exam_type> [--practice-exam]
```

- `course_code`: Folder under `Courses/` (quotes optional; spaces handled automatically, e.g., `COMP3004`, `"COMP 4102"`).
- `exam_type`: `midterm`, `midterm1`, `midterm2`, `final`, etc. Standard `midterm`/`final` writes `study_notes.html`; custom labels like `midterm2` write `study_notes_midterm2.html` so earlier guides are never overwritten.
- `--practice-exam`: Also generate a timed interactive practice exam (`practice_exam[_<exam>].html`).

**Scripts & Assets:** Bundled scripts live in the `scripts/` folder alongside this `SKILL.md` (e.g., `~/.agents/skills/note-creator/scripts/`, `~/.claude/skills/note-creator/scripts/`, `~/.codex/skills/note-creator/scripts/`, or `./skill/scripts/` inside the Note Creator repo). Set `SCRIPTS` to whichever exists before running commands.

---

## Pipeline (Follow Strictly)

### Step 1 — Discover & Convert (One Fast Command Pair)

Run discovery and parallel cached conversion from the project root:

```bash
for d in \
  "${HOME}/.agents/skills/note-creator/scripts" \
  "${HOME}/.claude/skills/note-creator/scripts" \
  "${HOME}/.codex/skills/note-creator/scripts" \
  "skill/scripts"; do
  [ -d "$d" ] && SCRIPTS="$d" && break
done

python3 "$SCRIPTS/discover.py" "<course_code>" <exam_type>
python3 "$SCRIPTS/convert_lectures.py" "<course_code>" --clusters 3
```

What these handle automatically:
- Fuzzy folder names (`Lecture Notes`, `Lecture Slides`, `Assignments`, `Supplemental`, `Past Exams`, `Textbook`) and `.pdf`, `.pptx`, `.md`, `.txt` files.
- Fast PyMuPDF extraction (~6–7× faster than `pdfplumber`), zero-dependency `.pptx` parsing (including speaker notes), mtime caching (instant re-runs), and `[visual: N img, M vec]` slide annotations so diagram-only slides aren't missed.
- Text-only now — **no slide images are rendered upfront**.
- Prints balanced ingestion clusters (`Cluster 1..3`) and converts `Supplemental/` and `Past Exams/` into `Converted/_supplemental/` and `Converted/_past_exams/`.

Report the brief file inventory to the user.

### Step 2 — Determine Scope & Strategy (Main Agent Only)

Read **only** the small high-signal files from `Converted/_supplemental/` and `Converted/_past_exams/` (plus 1–2 key assignments if short). Resolve scope via this priority chain:

1. **Review sheet exists** (for this `exam_type`): defines the exact section structure.
2. **Course outline / syllabus exists**: extract schedule & topics (`midterm` = topics before exam date; `final` = all).
3. **Neither exists**: derive topics from lecture filenames (`midterm` ≈ first half; `final` = all).

Use past/practice exams (when present) to calibrate topic weighting, question formats, fine distinctions, and exam duration.

### Step 3 — Parallel Ingestion (Subagents)

**Do NOT read all lecture `.md` files into the main context.**

Using the balanced clusters from Step 1 (trimmed to in-scope lectures), dispatch **2–3 read-only subagents in a single parallel turn**. Give each subagent its cluster's `.md` paths and ask for a structured, concise digest containing:
- Every definition (term + precise exam-grade gloss)
- Every formula, theorem, rule, legal test, algorithm, or code idiom
- Every distinct worked example and instructor warning / common mistake
- **Visual slides worth embedding** (look for `[visual: ...]` markers): exact `<lecture_name>/slide_<NNN>.png` + descriptive caption + target topic. Apply the test: *would a student lose understanding with text alone?* Only pick slides where visual structure matters (diagrams, graphs, UML, pipelines, derivations, architectures).
- Candidate **Spot-the-Flaw** misconceptions and **edge cases** ("when does this break?")
- Cross-topic links

If a low-text `[visual: ...]` slide looks critical and its meaning is unclear from surrounding slides, a subagent may inspect that specific page before choosing whether to embed it.

### Step 4 — Parallel Fragment Generation + Blueprint

**Never write `<head>`, `<style>`, `<script>`, sidebar TOC, or Skill Map HTML.** `build_guide.py` injects all CSS, JS, toolbar, sidebar TOC, and Skill Map automatically.

1. **Main agent writes two small files directly:**
   - `Courses/<CODE>/Generated/_intro.html`: Cover page, Exam Intelligence (if outline/review/past exams exist), Table of Contents, and a **Diagnostic Placement Quiz** (5–8 MCQs spanning easy → hard across sections, each tagged `data-section="sN"`).
   - `Courses/<CODE>/Generated/tutor_blueprint.md`: Compact reference for live **Socratic Tutor** sessions containing:
     - Course, exam type, and exam weighting
     - 2-level subskill tree matching `#s1..#sN`
     - Key distinctions, edge cases, and common exam traps per subskill
     - Exact paths to `Converted/<lecture>/<lecture>.md`

2. **In ONE parallel turn, spawn 2–3 section writer subagents** (plus a practice-exam writer if `--practice-exam` is set):
   - Partition sections `s1..sN` into contiguous ranges (`_part1.html`, `_part2.html`, `_part3.html`).
   - Give each writer: its section IDs/titles, its cluster digest(s), its assigned `<!-- SLIDE:... -->` placeholders, the list of earlier section titles (for interleaved review MCQs), and the **Component Schema** below.
   - Last writer also appends Cross-Topic Connections (`data-track="0"`, finals only) and the Quick Reference Appendix (`data-track="0"`).
   - If `--practice-exam` is set, the exam writer writes `Courses/<CODE>/Generated/_exam.html` mirroring past exam format/weighting (or outline format, or a balanced MCQ + short/long-answer exam).

### Step 5 — Assemble, Embed Slides & Verify (Single Command)

**Do NOT read `_part*.html` back into the main context.** Assemble on disk:

```bash
python3 "$SCRIPTS/build_guide.py" "<course_code>" \
  --mode notes --exam <exam_type> --title "<Course Name>" \
  --parts "Courses/<CODE>/Generated/_intro.html" \
          "Courses/<CODE>/Generated/_part1.html" \
          "Courses/<CODE>/Generated/_part2.html" \
          "Courses/<CODE>/Generated/_part3.html" \
  --clean
```

If `--practice-exam` was requested, also run:

```bash
python3 "$SCRIPTS/build_guide.py" "<course_code>" \
  --mode exam --exam <exam_type> --title "<Course Name>" \
  --duration <minutes> \
  --parts "Courses/<CODE>/Generated/_exam.html" \
  --clean
```

`build_guide.py` inlines all CSS/JS, auto-generates the sidebar TOC, lazily renders referenced slides as compact WebP base64 data URIs inside `.img-block.hideable`, deletes temp parts, and prints programmatic verification counts.

**Check the verification output:**
- `missing_slides` and `broken_anchors` must be `0`.
- Every tracked content section should have an inline `.quiz` (3–5 Qs), reveal cards, cloze deletions, and Spot-the-Flaw / edge-case coverage where relevant.
- Report final file path(s), sizes, `tutor_blueprint.md` path, and verification counts to the user.

---

## Content & Active-Recall Rules (Pass to Writers)

1. **Exhaust the material** — if a lecture spent a slide on it, cover it fully. Never say "refer to the lecture."
2. **Every definition → `.reveal` card** (never a plain `<blockquote>`).
3. **Every tracked `h1.section-title` → `.quiz` at the end** with 3–5 MCQs. For sections ≥ 2, include **1–2 interleaved review questions** from earlier sections (marked with `.interleaved-tag` and `data-section="sK"`). Every option feedback must explain *why*.
4. **Reasoning over rote memorization:**
   - Include **1–2 `.flaw` ("Spot the Flaw") cards** per major section presenting a plausible-but-wrong claim, derivation, code snippet, or argument.
   - Include **`.callout.edge`** ("Edge Case / When It Breaks") wherever boundary conditions or failure modes apply.
   - Include **1–3 `.cloze` spans** per section on must-memorize rules, formulas, or mnemonics (not narrative prose).
5. **Catalogues & pairs (domain-agnostic):**
   - Any discrete 5+ item catalogue (design patterns, ML architectures, legal torts/tests, data structures, leadership theories, protocols, etc.) → `.flipcard-grid`.
   - Any natural 5+ pair mapping (concept → property/category/complexity/use case) → `.match-game` (right column shuffled) at the end of that section.
6. **Runnable deterministic code** → wrap `<pre>` in `.predict` with expected stdout.
7. **Math & formulas** → use clean HTML/Unicode or native `<math>` (MathML) inside `<div class="formula">...</div>` (no external CDN scripts).
8. **Inline slide placeholders:** place `<!-- SLIDE:<lecture_name>/slide_<NNN>.png:<caption> -->` right *after* introducing the concept — never grouped at the bottom.

---

## Component Schema (Body-Only HTML)

### Intro (`_intro.html`)
```html
<div class="cover">
  <div class="course-code">COURSE_CODE</div>
  <h1>Course Name</h1>
  <div class="subtitle">Comprehensive Final Study Guide</div>
  <div class="meta-box">
    <p><strong>Assessment:</strong> Date, duration, weight</p>
    <p><strong>Scope:</strong> Lectures/topics covered</p>
    <p><strong>Format:</strong> Exam structure</p>
  </div>
</div>

<!-- Optional: only when review sheet / outline / past exams give real strategy -->
<div class="exam-intel">
  <h2>Exam Intelligence &amp; Strategy</h2>
  <ul><li><span class="tag">HIGH YIELD</span> ...</li></ul>
</div>

<div class="toc">
  <h2>Table of Contents</h2>
  <ol><li><a href="#s1">1. Major Topic</a><ol class="toc-sub"><li>Subtopic</li></ol></li></ol>
</div>

<!-- Diagnostic Placement Quiz (5-8 Qs spanning s1..sN, easy -> hard) -->
<div class="diagnostic">
  <div class="diagnostic-header"><h3>Pre-Study Diagnostic</h3></div>
  <div class="diagnostic-desc">Answer before reading to seed your Skill Map and spot weak sections.</div>
  <div class="quiz-q" data-section="s1">
    <div class="q-text">1. [Diagnostic question]</div>
    <ul class="quiz-opts">
      <li class="quiz-opt" data-letter="A">[Option]</li>
      <li class="quiz-opt" data-letter="B" data-correct="1">[Correct]</li>
      <li class="quiz-opt" data-letter="C">[Option]</li>
      <li class="quiz-opt" data-letter="D">[Option]</li>
    </ul>
    <div class="quiz-feedback"><strong>Why:</strong> [Concise explanation]</div>
  </div>
</div>
```

### Section Headings & Standard Blocks (`_partN.html`)
```html
<h1 class="section-title" id="s1"><span>1</span> Major Topic</h1>
<h2 class="topic">Subtopic</h2>
<h3 class="subtopic">Sub-subtopic</h3>

<blockquote class="key"><strong>Key Idea:</strong> ...</blockquote>
<blockquote class="warning"><strong>Common Mistake:</strong> ...</blockquote>
<div class="callout tip">...</div>
<div class="callout exam">...</div>
<div class="callout example">...</div>
<div class="callout edge">...</div>
<div class="formula">...</div>
<table class="compare-table"><thead><tr><th>Dimension</th><th>A</th><th>B</th></tr></thead><tbody>...</tbody></table>
<!-- SLIDE:Lecture_Name/slide_007.png:Descriptive caption -->
```
*(For non-tracked appendices like Cross-Topic Connections or Quick Reference, add `data-track="0"` on `<h1 class="section-title" id="s-ref" data-track="0">`. Wrap Quick Reference items in `<div class="quick-ref"><h3>Quick Reference</h3><ul>...</ul></div>`.)*

### Interactive Components (`_partN.html`)
```html
<!-- Reveal card (definitions) -->
<div class="reveal">
  <div class="reveal-prompt">What is <em>Term</em>?</div>
  <div class="reveal-hint">Click to reveal &mdash; try to recall first.</div>
  <div class="reveal-body">Precise exam-grade definition.</div>
</div>

<!-- Spot the Flaw card -->
<div class="flaw">
  <div class="flaw-badge">Spot the Flaw</div>
  <div class="flaw-claim">"Plausible-but-wrong statement, derivation, or code claim."</div>
  <div class="flaw-hint">Identify the exact error before clicking to reveal.</div>
  <div class="flaw-body"><strong>Flaw:</strong> Why it fails and what is actually true.</div>
</div>

<!-- Cloze deletion -->
The invariant requires <span class="cloze" data-answer="key term">key term</span>.

<!-- Inline section quiz (3-5 Qs; include 1-2 interleaved Qs in sections >= 2) -->
<div class="quiz" id="quiz-s2" data-section="s2">
  <div class="quiz-header"><h4>Section 2 &mdash; Topic Name</h4></div>
  <div class="quiz-q">
    <div class="q-text">1. [Question]</div>
    <ul class="quiz-opts">
      <li class="quiz-opt" data-letter="A">[Option]</li>
      <li class="quiz-opt" data-letter="B" data-correct="1">[Correct]</li>
      <li class="quiz-opt" data-letter="C">[Option]</li>
      <li class="quiz-opt" data-letter="D">[Option]</li>
    </ul>
    <div class="quiz-feedback"><strong>Why:</strong> [Explanation]</div>
  </div>
  <div class="quiz-q" data-section="s1">
    <div class="q-text"><span class="interleaved-tag">Spaced Review &middot; S1</span> 4. [Recall question from earlier section]</div>
    ...
  </div>
</div>

<!-- Flip card catalogue (5+ items) -->
<div class="flipcard-grid">
  <div class="flipcard"><div class="flipcard-inner">
    <div class="flipcard-front">
      <div class="card-cat">Category</div>
      <div class="card-name">Item Name</div>
      <div class="card-front-text">One-sentence problem or cue</div>
      <div class="flip-hint">click to flip &rarr;</div>
    </div>
    <div class="flipcard-back">
      <div class="back-section"><div class="back-label">Core Mechanism</div><p>...</p></div>
      <div class="back-section"><div class="back-label">When to Use / Applies</div><p>...</p></div>
      <div class="back-section"><div class="back-label">Exam Signal / Edge Case</div><p>...</p></div>
    </div>
  </div></div>
</div>

<!-- Matching game (5+ pairs, right column shuffled) -->
<div class="match-game" id="match-topic">
  <h4>Match each concept to its defining property</h4>
  <div class="match-instruct">Click one tile from each column.</div>
  <div class="match-grid">
    <div class="match-col">
      <div class="match-tile" data-pair="0" data-side="L">Left A</div>
      <div class="match-tile" data-pair="1" data-side="L">Left B</div>
    </div>
    <div class="match-col">
      <div class="match-tile" data-pair="1" data-side="R">Right B</div>
      <div class="match-tile" data-pair="0" data-side="R">Right A</div>
    </div>
  </div>
  <div class="match-status"></div>
</div>

<!-- Predict-the-output (deterministic runnable code only) -->
<div class="predict">
  <div class="predict-prompt">What does running <code>fn()</code> print?</div>
  <pre><code>...</code></pre>
  <button type="button" class="predict-btn">Reveal Output</button>
  <div class="predict-output">expected stdout</div>
</div>
```

### Practice Exam (`_exam.html`)
```html
<div class="cover">...</div>
<div class="instructions-box"><h3>Instructions</h3><ul>...</ul></div>

<h1 class="section-title" id="part-a"><span>Part A</span> Multiple Choice</h1>
<div class="question" data-answer="b" data-topic="Topic Name">
  <span class="q-marks">2 marks</span>
  <div class="q-stem"><span class="q-num">Q1.</span> Question stem</div>
  <ul class="options">
    <li data-letter="a">(a) Option A</li>
    <li data-letter="b">(b) Correct option</li>
    <li data-letter="c">(c) Option C</li>
    <li data-letter="d">(d) Option D</li>
  </ul>
  <div class="mcq-feedback"><strong>Why:</strong> Explanation.</div>
</div>

<h1 class="section-title" id="part-b"><span>Part B</span> Short &amp; Long Answer</h1>
<div class="scenario-box"><h4>Scenario</h4><p>...</p></div>
<div class="question">
  <span class="q-marks">15 marks</span>
  <div class="q-stem"><span class="q-num">Q1.</span> Problem prompt</div>
</div>

<div class="page-break"></div>
<div class="answer-section-gate">
  <p>Attempt all questions before opening the full answer key.</p>
  <button type="button" class="gate-btn">Show Answer Key</button>
</div>
<div class="answer-section-hidden">
  <div class="answer-key"><h3>Part A Answer Key Summary</h3>...</div>
  <div class="reveal-answer">
    <strong>Part B &mdash; Q1 Model Solution</strong>
    <div class="reveal-body">Complete worked solution + marking rubric.</div>
  </div>
</div>
```
