# create-notes

A Claude Code skill that generates comprehensive, interactive study guides from raw course materials. Feed it your lecture slides, assignments, and review sheets — it produces a self-contained HTML study guide with built-in active recall, quizzing, and a practice exam.

Built for students who want to study smarter, not just read passively.

## What it produces

**`study_notes.html`** — a full study guide with:
- Every concept from your lectures explained at exam depth
- Lecture slide diagrams embedded inline where visuals matter
- Click-to-reveal definition cards (forces you to recall before reading)
- 3-5 MCQ quiz questions after every section with instant feedback
- Flip cards for pattern/concept catalogues
- Matching games for paired concepts (pattern to category, phase to work product, etc.)
- Predict-the-output wrappers on code examples
- Cloze deletions on critical rules and mnemonics
- Blurred diagram overlays ("try to draw this first, then click to check")
- Sticky sidebar TOC with scroll-spy and a reading progress bar
- Dark mode toggle (persists across sessions)
- Prints cleanly to PDF — all interactive elements collapse to static content

**`practice_exam.html`** (optional) — a timed practice exam with:
- Clickable MCQ options with instant right/wrong feedback and explanations
- Live score tracker
- Answer key hidden behind a gate button so you can't accidentally peek
- Part B model answers behind click-to-reveal cards
- Dark mode toggle (shared preference with study notes)

Both files are fully self-contained — no server, no build step, no internet required. Open in any browser.

## Installation

### Prerequisites

The skill requires these Python packages for PDF processing during generation:

```bash
pip install marker-pdf pymupdf pdfplumber
```

`marker` handles markdown extraction from lecture PDFs. `pymupdf` renders individual slides as images. `pdfplumber` is a fallback if `marker` fails on a particular PDF.

### Installing the skill

Copy the skill into your Claude Code skills directory:

```bash
mkdir -p ~/.claude/skills/create-notes
cp skill/SKILL.md ~/.claude/skills/create-notes/SKILL.md
```

The skill is now available as `/create-notes` in any Claude Code session whose working directory contains a `Courses/` folder.

## Usage

```
/create-notes <course_code> <exam_type> [--practice-exam]
```

| Parameter | Required | Values | Description |
|---|---|---|---|
| `course_code` | Yes | e.g. `COMP1405` | Must match a folder name under `Courses/` |
| `exam_type` | Yes | `midterm` or `final` | Controls which lectures are in scope |
| `--practice-exam` | No | flag | Also generates a practice exam with answer key |

### Examples

```
/create-notes COMP1405 final --practice-exam
/create-notes BUSI1001 midterm
```

## Directory structure

The skill expects your course materials in a specific layout relative to the project root. Create this structure before running the skill:

```
your-project/
  Courses/
    COMP1405/
      Lecture Notes/        <-- REQUIRED
      Assignments/          <-- optional
      Supplemental/         <-- optional
      Past Exams/           <-- optional
```

### `Lecture Notes/` (required)

Your lecture slide decks as PDF files. This is the primary source material.

```
Lecture Notes/
  Lecture01_Intro.pdf
  Lecture02_Variables.pdf
  Lecture03_ControlFlow.pdf
  Lecture04_Functions.pdf
  ...
```

**Format:** PDF slide decks. One file per lecture or topic. Filenames are used for ordering when no outline exists, so a sensible naming scheme helps (e.g., `Lecture01_Topic.pdf`, `Lecture02_Topic.pdf`).

### `Assignments/` (optional)

Assignments, project deliverables, and lab exercises. The skill uses these to pull real applied examples into the guide.

```
Assignments/
  A1.pdf
  A2.pdf
  ProjectSpec.pdf
```

**Format:** PDF. Any assignment, deliverable, or lab handout.

### `Supplemental/` (optional)

Supporting documents that shape the guide's structure and scope. Three specific files are recognized:

```
Supplemental/
  courseOutline.pdf       <-- course schedule, grading, topic list
  finalExamReview.pdf     <-- review sheet for the final
  midtermReview.pdf       <-- review sheet for the midterm
```

**Format:** PDF. The filenames above are the exact names the skill looks for.

- **Review sheets** (`finalExamReview.pdf` / `midtermReview.pdf`) are the highest-priority scope source. If one exists, it defines the topic structure of the entire guide. Every item on the review sheet becomes a section.
- **Course outline** (`courseOutline.pdf`) is used when no review sheet exists. The skill extracts the topic schedule and determines which lectures fall before the midterm vs. after.
- If neither exists, the skill derives topics from lecture filenames and content.

### `Past Exams/` (optional)

Previous exams for the course. When available, these deeply influence the output — they shape topic weighting, explanation depth, question style, comparison tables, and the practice exam format.

```
Past Exams/
  2024_final.pdf
  2023_midterm.pdf
```

**Format:** PDF. Any past exam, sample exam, or practice test from previous years.

## How scope is determined

The skill uses a fallback chain to decide what topics the guide covers:

| Priority | Source | Behaviour |
|---|---|---|
| 1 | Review sheet exists | Review sheet defines topics; lectures fill the content |
| 2 | No review sheet, outline exists | Outline topics + lectures up to the exam point |
| 3 | Neither exists | Derives topics from lecture filenames and content |

For `midterm`, only lectures up to the midterm point are in scope. For `final`, everything is included.

## Output

Generated files are written to `Courses/<COURSE_CODE>/Generated/`:

```
Courses/
  COMP1405/
    Generated/
      study_notes.html        <-- always produced
      practice_exam.html       <-- only with --practice-exam flag
    Converted/                 <-- intermediate files (markdown + slide images)
      Lecture01_Intro/
        Lecture01_Intro.md
        slides/
          slide_001.png
          slide_002.png
          ...
```

### Viewing the output

Open `study_notes.html` or `practice_exam.html` in any modern browser (Chrome recommended). No server needed — it's a single self-contained HTML file.

### Exporting to PDF

The guide is designed for dual use — interactive study in the browser and clean static PDFs:

1. Open the file in Chrome
2. `Cmd+P` (or `Ctrl+P`)
3. Set destination to "Save as PDF"
4. Print

All interactive elements (quizzes, reveals, blurred diagrams, flip cards) collapse gracefully in print. The PDF shows all content expanded with correct answers highlighted.

## Interactive features

Every feature is designed around the testing effect — the most evidence-backed study technique. The guide forces you to actively recall before passively reading.

| Feature | What it does | Where it appears |
|---|---|---|
| **Reveal cards** | Definition hidden behind "What is X?" prompt — click to show | Every definition in the guide |
| **Inline MCQs** | 3-5 questions per section with instant feedback | End of every content section |
| **Hide-the-diagram** | Diagram blurred behind "try to draw this first" overlay | Every embedded lecture slide |
| **Cloze deletions** | Key terms blanked in critical rules — click to reveal | Mnemonics, formulas, rules |
| **Flip cards** | Front: name + problem. Back: purpose + when-to-use | Design pattern catalogues, any 5+ item set |
| **Matching games** | Click pairs from two columns to match | Paired concepts (pattern/category, phase/artifact) |
| **Predict-the-output** | Code shown, output hidden — guess then reveal | Code blocks with deterministic stdout |
| **Sidebar TOC** | Fixed sidebar with scroll-spy highlighting | Left side of viewport (hides on narrow screens) |
| **Progress bar** | Reading progress as a thin bar at the top | Top of page |
| **Dark mode** | Full dark theme toggle, persists in localStorage | Top-right corner button |

### Practice exam specific

| Feature | What it does |
|---|---|
| **Clickable MCQs** | Click an option — instant correct/incorrect with explanation |
| **Score tracker** | Live "N / M correct" widget in the top-right |
| **Answer key gate** | Entire answer key hidden behind a reveal button |
| **Part B reveals** | Each model answer subsection behind a click-to-reveal card |

## How it works internally

The skill follows a strict 5-step pipeline:

1. **Validate & Discover** — scans the course directory structure
2. **Determine Topic Scope** — resolves what topics to cover using the fallback chain
3. **Convert & Ingest** — converts lecture PDFs to markdown (via `marker`) and renders slides as PNG images (via `pymupdf`). Reads all source material into context.
4. **Build the Study Guide** — generates the full HTML with embedded images, interactive components, quizzes, flip cards, matching games, cloze deletions, and all supporting CSS/JS
5. **Practice Exam** (if flagged) — generates a separate exam file mirroring past exam format when available

The output is a single HTML file with all CSS inline in a `<style>` block, all images base64-embedded, and all JavaScript in inline `<script>` blocks. No external dependencies at runtime.

## Customization

The skill is defined entirely in `SKILL.md`. To customize:

- **CSS theme** — edit the `:root` variables in the CSS Template section to change colors
- **Interactive features** — the rules in Step 4.4 control what interactive elements are generated. Adjust thresholds (e.g., flip cards for catalogues with 5+ items) by editing those rules.
- **Content depth** — Rule 1 ("Exhaust the Source Material") sets the comprehensiveness bar. The skill is designed to never summarize — it matches or exceeds lecture depth.
- **Dark mode palette** — the `body.dark` CSS overrides are in the CSS Template section

## Limitations

- **PDF quality matters.** Scanned PDFs without OCR will produce poor markdown extraction. Best results come from native digital PDFs (e.g., PowerPoint exported to PDF).
- **Context window.** Very large courses (30+ dense lectures) may need to be processed in parts. The skill reads all converted markdown into context before generating.
- **No automated PDF export.** The HTML-to-PDF step is manual (print from Chrome). This is intentional — it avoids headless browser dependencies.
- **Browser-only interactivity.** The interactive features require JavaScript. The print/PDF fallback shows all content statically.

## License

MIT
