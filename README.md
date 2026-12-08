# Note Creator

An AI agent skill that turns raw university course materials (lecture slides, assignments, review sheets, and past exams) into fast, self-contained, active-recall HTML study guides, timed practice exams, and **Socratic Tutor** blueprints.

Built for students who want to actively test themselves — and designed to run fast and token-efficiently on large courses.

## What It Produces

### `study_notes.html` (or `study_notes_<exam>.html` for custom exam labels like `midterm2`)
- **Exhaustive exam-depth coverage** from every in-scope lecture, assignment, and review sheet
- **Pre-study Diagnostic Quiz** that seeds your mastery tracker and tells you which sections to study first
- **0–5 Skill Map & Mastery Tracker** (persisted in `localStorage`) with clickable self-rating and color-coded sidebar dots
- **Click-to-reveal definition cards** (recall before reading)
- **Spot-the-Flaw reasoning cards** (plausible-but-wrong claims you must diagnose before revealing)
- **Inline MCQs (3–5 per section)** with instant explanations + **interleaved spaced-review** questions pulled from earlier sections
- **Edge Case / "When It Breaks" callouts**
- **Blurred slide-diagram overlays** (lazily rendered from source PDFs as compact WebP images)
- **Flip-card catalogues** (patterns, algorithms, torts, architectures, theories, etc.)
- **Matching games**, **cloze deletions**, **predict-the-output** code blocks, and native **MathML** formula blocks
- **One-click Socratic Tutor Export** — copies a `resume from:` state block of your weak topics and missed questions compatible with [Jane Street's `socratic-tutor` skill](https://github.com/janestreet/agent_skills/blob/master/socratic-tutor/SKILL.md)
- **Dark mode** (persists across sessions) and **clean PDF print export** (automatically unblurs diagrams, expands answers, and highlights correct options)

### `practice_exam.html` (with `--practice-exam`)
- **Countdown timer** (Start / Pause / Reset with amber & red warnings)
- **Clickable MCQs** with instant explanations and live **score tracker**
- **Missed Only** filter + `localStorage` persistence + Reset button
- **Gated Answer Key** and click-to-reveal **Part B model solutions**
- **One-click Socratic Tutor Export** of missed questions

### `tutor_blueprint.md`
A compact course-grounded syllabus map (2-level subskill tree, past-exam weighting, key distinctions/traps, and converted lecture paths) so live `/socratic-tutor` sessions drill you strictly on your professor's material.

Both HTML files are **100% self-contained** — no server, no build step, no runtime dependencies. Open directly in any browser.

---

## Architecture (Fast & Token-Efficient)

All CSS, JavaScript, and Python tooling live outside `SKILL.md` so the agent spends zero tokens regenerating boilerplate:

```
skill/
├── SKILL.md                  # Lean (~250-line) orchestration prompt
├── assets/
│   ├── base.css              # Shared theme, typography, dark mode, print styles
│   ├── study_notes.css       # Study guide interactive styles
│   ├── practice_exam.css     # Practice exam HUD, timer, MCQs, gates
│   ├── study_notes.js        # Skill Map, diagnostic, persistence, Socratic export
│   └── practice_exam.js      # Timer, scoring, missed filter, Socratic export
└── scripts/
    ├── discover.py           # Fuzzy course/folder scanner & scope priority detector
    ├── convert_lectures.py   # Parallel cached PyMuPDF / .pptx / .md converter
    └── build_guide.py        # Disk-level HTML stitcher, lazy WebP slide embedder, verifier
```

**Why it runs fast:**
- **PyMuPDF (`fitz`) primary extraction** (~6–7× faster than `pdfplumber`) with mtime caching and automatic `[visual: ...]` slide flagging (`marker_single` is only invoked for scanned PDFs).
- **Zero-dependency `.pptx` parsing** (extracts slides + speaker notes directly via `zipfile`).
- **Lazy slide rendering** — only slides actually referenced by `<!-- SLIDE:... -->` placeholders are rendered, encoded as compact WebP (~70–85% smaller than PNG).
- **Parallel ingestion & parallel writing** — balanced lecture clusters are digested in parallel, section HTML fragments + practice exam are written in one parallel wave, and `build_guide.py` stitches and verifies everything directly on disk in under a second.

---

## Installation

### Prerequisites

```bash
pip install pymupdf pillow pdfplumber
# Optional (only needed for scanned PDFs without embedded text):
pip install marker-pdf
```

### Installing the Skill

Note Creator follows the open **Agent Skills** format (`SKILL.md` + `scripts/` + `assets/`) and works with any compatible AI agent (Claude Code, Codex, Antigravity, Cursor, etc.). Copy `skill/` into your agent's skills directory:

```bash
# Set SKILLS_DIR to your agent's skills folder:
# e.g. ~/.agents/skills, ~/.claude/skills, ~/.codex/skills, etc.
SKILLS_DIR=~/.agents/skills
mkdir -p "$SKILLS_DIR/note-creator"
cp -R skill/* "$SKILLS_DIR/note-creator/"
```

The skill is now available as `/note-creator` (or by asking your agent to use `note-creator`) in any session whose working directory contains your course folders (either under `Courses/<COURSE_CODE>/` or directly as `<COURSE_CODE>/`).

---

## Usage

```
/note-creator "<course_code>" <exam_type> [--practice-exam]
```

| Parameter | Required | Examples | Description |
|---|---|---|---|
| `course_code` | Yes | `COMP3004`, `"COMP 4102"` | Matches a folder under `Courses/` (fuzzy whitespace/case matching) |
| `exam_type` | Yes | `midterm`, `midterm2`, `final` | Controls scope and output filename (`midterm2` → `study_notes_midterm2.html`) |
| `--practice-exam` | No | flag | Also generates a timed interactive practice exam |

### Examples

```
/note-creator COMP3004 final --practice-exam
/note-creator "COMP 4102" midterm2 --practice-exam
/note-creator "BUSI 2601" midterm
```

---

## Directory Structure

Place course materials under `Courses/<COURSE_CODE>/`. Folder names are matched flexibly (e.g., `Lecture Notes` or `Lecture Slides`; `.pdf`, `.pptx`, `.md`, and `.txt` are all supported):

```
Note Creator/
  Courses/
    COMP3004/
      Lecture Notes/        # or Lecture Slides/ (required)
      Assignments/          # optional (assignments, labs, tutorials)
      Supplemental/         # optional (review sheets, course outlines, guides)
      Past Exams/           # optional (previous/practice exams)
      Textbook/             # optional
```

### Scope Priority Chain

| Priority | Source | Behaviour |
|---|---|---|
| 1 | Review sheet / exam guide exists | Defines exact topic structure; lectures fill depth |
| 2 | Course outline / syllabus exists | Schedule determines in-scope topics up to the exam |
| 3 | Neither exists | Derives topic structure from lecture filenames & content |

### Output

Generated files live in `Courses/<COURSE_CODE>/Generated/`:

```
Courses/COMP3004/
  Converted/                # Cached markdown extractions (re-runs skip unchanged files)
  Generated/
    study_notes.html        # Interactive study guide (or study_notes_<exam>.html)
    practice_exam.html      # Timed practice exam (when --practice-exam is set)
    tutor_blueprint.md      # Course-grounded blueprint for /socratic-tutor
```

### Exporting to PDF

1. Open `study_notes.html` or `practice_exam.html` in Chrome
2. `Cmd+P` / `Ctrl+P` → **Save as PDF**
3. All interactive scaffolding collapses cleanly: dark mode is disabled, diagrams unblur, reveals/clozes/answers expand, and correct MCQ options are highlighted.

### Pairing with Socratic Tutor

Note Creator is designed to pair with [Jane Street's `socratic-tutor` skill](https://github.com/janestreet/agent_skills/tree/master/socratic-tutor) (not bundled in this repo — install it directly from Jane Street's repository):

```bash
SKILLS_DIR=~/.agents/skills   # or ~/.claude/skills, ~/.codex/skills, etc.
mkdir -p "$SKILLS_DIR/socratic-tutor"
curl -fsSL https://raw.githubusercontent.com/janestreet/agent_skills/master/socratic-tutor/SKILL.md \
  -o "$SKILLS_DIR/socratic-tutor/SKILL.md"
```

Then run the active-recall loop:
1. Take the diagnostic & study in `study_notes.html` (or take `practice_exam.html`).
2. Click **Socratic Export** in the top-right toolbar (or inside the Skill Map).
3. Start a `/socratic-tutor` session and paste the copied `resume from:` block — it picks up directly on your weak sections (`≤ 2/5`) and missed questions, grounded strictly in `tutor_blueprint.md`.

---

## Credits & Acknowledgements

- **[Jane Street — `socratic-tutor`](https://github.com/janestreet/agent_skills/tree/master/socratic-tutor)** (from [`janestreet/agent_skills`](https://github.com/janestreet/agent_skills), licensed under the [MIT License](https://github.com/janestreet/agent_skills/blob/master/LICENSE.md)): Note Creator's 0–5 Skill Map progression, `tutor_blueprint.md` structure, and one-click `resume from:` export format are built to interoperate with Jane Street's Socratic Tutor skill. Their skill is not redistributed here; please install it directly from their repository.

---

## License

[MIT](LICENSE.txt) — Copyright (c) 2026 TawanaH. Third-party Python dependencies listed under Prerequisites are installed separately by the user under their own respective licenses.
