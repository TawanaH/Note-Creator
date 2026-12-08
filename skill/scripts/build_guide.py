"""Fast, zero-token-waste HTML assembler, lazy slide embedder, and verifier for Note Creator.

Usage:
    # Study guide
    python3 build_guide.py "<course_code>" --mode notes --exam final \\
        --title "Computer Vision" --parts _intro.html _part1.html _part2.html [--clean]

    # Practice exam
    python3 build_guide.py "<course_code>" --mode exam --exam final \\
        --title "Computer Vision" --duration 120 --parts _exam.html [--clean]

What it does in <1s without spending LLM tokens:
1. Concatenates HTML body parts directly on disk.
2. Auto-generates the sticky sidebar TOC (with mastery dots) from h1.section-title[id].
3. Inlines bundled CSS & JS from ../assets/ into one self-contained offline HTML file.
4. Lazily renders referenced <!-- SLIDE:<lecture>/slide_NNN.png:<caption> --> placeholders
   directly from source PDFs as compact WebP (or JPEG/PNG) base64 data URIs.
5. Programmatically verifies interactive coverage, missing slides, and broken anchors.
"""

import argparse
import base64
import html as html_mod
import io
import re
import sys
from pathlib import Path

from discover import discover

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
SLIDE_RE = re.compile(r"<!--\s*SLIDE:(.+?)/slide_(\d+)\.(?:png|webp|jpg|jpeg):(.+?)\s*-->")
H1_SECTION_RE = re.compile(
    r'<h1\b([^>]*class="[^"]*section-title[^"]*"[^>]*)>(.*?)</h1>',
    re.DOTALL | re.IGNORECASE,
)


def safe_name(p: Path) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", p.stem).strip("_") or "doc"


def strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def build_sidebar_toc(body_html: str) -> str:
    items: list[str] = []
    for attrs, inner in H1_SECTION_RE.findall(body_html):
        id_m = re.search(r'\bid="([^"]+)"', attrs)
        if not id_m:
            continue
        sec_id = id_m.group(1)
        untracked = 'data-track="0"' in attrs
        label = html_mod.escape(strip_tags(inner))
        dot = "" if untracked else '<span class="sidebar-dot" data-lvl="0"></span>'
        items.append(f'    <li><a href="#{html_mod.escape(sec_id)}"><span>{label}</span>{dot}</a></li>')
    if not items:
        return ""
    return (
        '<nav class="sidebar-toc" aria-label="Section navigation">\n'
        '  <h4>Sections <span class="sidebar-overall">0%</span></h4>\n'
        "  <ol>\n"
        + "\n".join(items)
        + "\n  </ol>\n"
        "</nav>\n"
    )


def notes_toolbar_html() -> str:
    return (
        '<div class="nc-toolbar">\n'
        '  <button class="nc-btn" id="ncRevealAll" type="button" title="Reveal all cards, diagrams, and clozes">Reveal All</button>\n'
        '  <button class="nc-btn nc-btn-accent" id="ncCopyTutor" type="button" title="Copy weak topics as a Socratic Tutor resume block">Socratic Export</button>\n'
        '  <button class="nc-btn" id="ncResetProgress" type="button" title="Clear saved quiz and mastery state">Reset</button>\n'
        '  <button class="dark-toggle" id="darkToggle" type="button" aria-label="Toggle dark mode">\n'
        '    <span class="icon" id="darkIcon">&#9789;</span>\n'
        '    <span id="darkLabel">Dark</span>\n'
        "  </button>\n"
        "</div>\n"
    )


def exam_chrome_html(duration: int) -> str:
    return (
        '<div class="exam-hud">\n'
        '  <div class="score-tracker">0 / 0 correct (0 total)</div>\n'
        '  <div class="exam-timer" id="examTimer">\n'
        f'    <span id="timerDisplay">{duration}:00</span>\n'
        '    <button type="button" class="timer-btn" id="timerToggle">Start</button>\n'
        '    <button type="button" class="timer-btn" id="timerReset">Reset</button>\n'
        "  </div>\n"
        "</div>\n"
        '<div class="nc-toolbar">\n'
        '  <button class="nc-btn" id="ncFilterMissed" type="button">Missed Only</button>\n'
        '  <button class="nc-btn nc-btn-accent" id="ncCopyTutor" type="button" title="Copy missed questions as a Socratic Tutor resume block">Socratic Export</button>\n'
        '  <button class="nc-btn" id="ncResetExam" type="button">Reset</button>\n'
        '  <button class="dark-toggle" id="darkToggle" type="button" aria-label="Toggle dark mode">\n'
        '    <span class="icon" id="darkIcon">&#9789;</span>\n'
        '    <span id="darkLabel">Dark</span>\n'
        "  </button>\n"
        "</div>\n"
    )


def encode_pixmap(pix, fmt: str, quality: int) -> tuple[str, bytes]:
    fmt = fmt.lower()
    if fmt in ("webp", "jpeg", "jpg"):
        try:
            from PIL import Image

            mode = "RGBA" if pix.alpha else "RGB"
            img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
            if fmt in ("jpeg", "jpg") and img.mode != "RGB":
                img = img.convert("RGB")
            buf = io.BytesIO()
            if fmt == "webp":
                img.save(buf, format="WEBP", quality=quality, method=4)
                return "image/webp", buf.getvalue()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            return "image/jpeg", buf.getvalue()
        except Exception:
            pass
    return "image/png", pix.tobytes("png")


def embed_slides(body_html: str, course_info: dict, fmt: str = "webp", scale: float = 1.5, quality: int = 82) -> tuple[str, int, list[str]]:
    matches = SLIDE_RE.findall(body_html)
    if not matches:
        return body_html, 0, []

    import fitz

    # Index all PDFs across lectures, supplemental, assignments, textbook
    pdf_by_name: dict[str, Path] = {}
    for key in ("lectures", "supplemental", "assignments", "past_exams", "textbook"):
        for p_str in course_info.get(key, []):
            p = Path(p_str)
            if p.suffix.lower() == ".pdf":
                pdf_by_name[safe_name(p)] = p
                pdf_by_name[p.stem] = p

    pdf_cache: dict[str, "fitz.Document"] = {}
    embedded = 0
    missing: list[str] = []

    def open_pdf(lecture: str):
        if lecture in pdf_cache:
            return pdf_cache[lecture]
        path = pdf_by_name.get(lecture) or pdf_by_name.get(re.sub(r"[^A-Za-z0-9._-]", "_", lecture).strip("_"))
        if path is None:
            return None
        doc = fitz.open(str(path))
        pdf_cache[lecture] = doc
        return doc

    def repl(m: re.Match) -> str:
        nonlocal embedded
        lecture = m.group(1).strip()
        num = int(m.group(2))
        caption_raw = m.group(3).strip()
        caption_esc = html_mod.escape(html_mod.unescape(caption_raw), quote=True)

        doc = open_pdf(lecture)
        if doc is None or num < 1 or num > len(doc):
            missing.append(f"{lecture}/slide_{num:03d}")
            return f"<!-- MISSING: {html_mod.escape(lecture)}/slide_{num:03d} -->"

        pix = doc[num - 1].get_pixmap(matrix=fitz.Matrix(scale, scale))
        mime, raw_bytes = encode_pixmap(pix, fmt, quality)
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        embedded += 1
        return (
            '<div class="img-block hideable">'
            f'<img src="data:{mime};base64,{b64}" alt="{caption_esc}" loading="lazy">'
            f'<div class="caption">Figure: {caption_esc}</div>'
            '<div class="img-overlay" role="button" tabindex="0">'
            f'<div class="img-overlay-title">{caption_esc}</div>'
            '<div class="img-overlay-hint">Try to draw or recall this diagram. Click to reveal.</div>'
            "</div>"
            "</div>"
        )

    out = SLIDE_RE.sub(repl, body_html)
    for d in pdf_cache.values():
        d.close()
    return out, embedded, missing


def verify_html(full_html: str, mode: str) -> dict[str, int]:
    # Strip <script> and <style> blocks so JS string templates don't skew counts or anchors
    body_only = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", full_html, flags=re.DOTALL | re.IGNORECASE)
    counts: dict[str, int] = {}
    if mode == "notes":
        counts["sections"] = len(H1_SECTION_RE.findall(body_only))
        diag_m = re.search(r'<div class="diagnostic"[^>]*>.*?(?=<h1\b|<div class="skill-map"|$)', body_only, re.DOTALL)
        counts["diagnostic_qs"] = len(re.findall(r'class="quiz-q"', diag_m.group(0))) if diag_m else 0
        counts["reveal_cards"] = len(re.findall(r'class="reveal(?:\s|")', body_only))
        counts["flaw_cards"] = len(re.findall(r'class="flaw(?:\s|")', body_only))
        counts["quizzes"] = len(re.findall(r'class="quiz(?:\s|")', body_only))
        counts["quiz_qs"] = len(re.findall(r'class="quiz-q"', body_only)) - counts["diagnostic_qs"]
        counts["interleaved_qs"] = len(re.findall(r'class="interleaved-tag"', body_only))
        counts["hideable_slides"] = len(re.findall(r'class="img-block hideable"', body_only))
        counts["flipcard_grids"] = len(re.findall(r'class="flipcard-grid"', body_only))
        counts["flipcards"] = len(re.findall(r'class="flipcard(?:\s|")', body_only))
        counts["match_games"] = len(re.findall(r'class="match-game"', body_only))
        counts["cloze_spans"] = len(re.findall(r'class="cloze(?:\s|")', body_only))
        counts["predict_blocks"] = len(re.findall(r'class="predict(?:\s|")', body_only))
    else:
        counts["mcq_questions"] = len(re.findall(r'class="question"[^>]*data-answer=', body_only))
        counts["reveal_answers"] = len(re.findall(r'class="reveal-answer(?:\s|")', body_only))
        counts["answer_gates"] = len(re.findall(r'class="answer-section-gate"', body_only))
        counts["hideable_slides"] = len(re.findall(r'class="img-block hideable"', body_only))

    counts["missing_slides"] = len(re.findall(r"<!-- MISSING:", body_only))
    counts["unreplaced_slides"] = len(SLIDE_RE.findall(body_only))

    ids = set(re.findall(r'\bid="([^"]+)"', body_only))
    hrefs = set(re.findall(r'href="#([^"]+)"', body_only))
    counts["broken_anchors"] = len(hrefs - ids)
    return counts


def default_out_path(course_dir: Path, mode: str, exam: str) -> Path:
    gen_dir = course_dir / "Generated"
    gen_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", exam.lower()).strip("_")
    base = "study_notes" if mode == "notes" else "practice_exam"
    if slug in ("", "final", "midterm"):
        return gen_dir / f"{base}.html"
    return gen_dir / f"{base}_{slug}.html"


def main():
    ap = argparse.ArgumentParser(description="Assemble Note Creator HTML with bundled assets and lazy slide images.")
    ap.add_argument("course_code")
    ap.add_argument("--mode", choices=("notes", "exam"), default="notes")
    ap.add_argument("--exam", default="final", help="Exam label, e.g. final, midterm, midterm2")
    ap.add_argument("--title", default="", help="Document title (defaults to course code)")
    ap.add_argument("--duration", type=int, default=120, help="Exam duration in minutes (exam mode)")
    ap.add_argument("--parts", nargs="+", required=True, help="Ordered HTML body part files to stitch")
    ap.add_argument("--out", default="", help="Output HTML path (optional)")
    ap.add_argument("--format", dest="img_fmt", choices=("webp", "jpeg", "png"), default="webp")
    ap.add_argument("--scale", type=float, default=1.5)
    ap.add_argument("--quality", type=int, default=82)
    ap.add_argument("--clean", action="store_true", help="Delete temporary part files after successful build")
    args = ap.parse_args()

    info = discover(args.course_code, args.exam)
    course_dir = Path(info["course_dir"])
    course_name = info["course_code"]

    part_paths = [Path(p) for p in args.parts]
    body_chunks: list[str] = []
    for p in part_paths:
        if not p.exists():
            print(f"ERROR: part file not found: {p}", file=sys.stderr)
            sys.exit(1)
        body_chunks.append(p.read_text(encoding="utf-8"))
    body_html = "\n\n".join(body_chunks)

    # Strip accidental full-doc wrapper if a writer emitted one
    body_m = re.search(r"<body[^>]*>(.*)</body>", body_html, re.DOTALL | re.IGNORECASE)
    if body_m:
        body_html = body_m.group(1)

    body_html, embedded, missing = embed_slides(
        body_html, info, fmt=args.img_fmt, scale=args.scale, quality=args.quality
    )

    base_css = (ASSETS_DIR / "base.css").read_text(encoding="utf-8")
    mode_css = (ASSETS_DIR / ("study_notes.css" if args.mode == "notes" else "practice_exam.css")).read_text(encoding="utf-8")
    mode_js = (ASSETS_DIR / ("study_notes.js" if args.mode == "notes" else "practice_exam.js")).read_text(encoding="utf-8")

    title_str = args.title or f"{course_name} — {args.exam.title()} {'Study Guide' if args.mode == 'notes' else 'Practice Exam'}"
    blueprint_path = str((course_dir / "Generated" / "tutor_blueprint.md").resolve())

    if args.mode == "notes":
        sidebar = "" if 'class="sidebar-toc"' in body_html else build_sidebar_toc(body_html)
        chrome = sidebar + notes_toolbar_html()
        body_attrs = (
            f'data-course="{html_mod.escape(course_name, quote=True)}" '
            f'data-exam="{html_mod.escape(args.exam, quote=True)}" '
            f'data-blueprint="{html_mod.escape(blueprint_path, quote=True)}"'
        )
    else:
        chrome = exam_chrome_html(args.duration)
        body_attrs = (
            f'data-course="{html_mod.escape(course_name, quote=True)}" '
            f'data-exam="{html_mod.escape(args.exam, quote=True)}" '
            f'data-blueprint="{html_mod.escape(blueprint_path, quote=True)}" '
            f'data-duration="{args.duration}"'
        )

    full_html = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="UTF-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f"  <title>{html_mod.escape(title_str)}</title>\n"
        "  <style>\n"
        f"{base_css}\n"
        f"{mode_css}\n"
        "  </style>\n"
        "</head>\n"
        f"<body {body_attrs}>\n"
        '<div class="reading-progress"></div>\n'
        f"{chrome}"
        f"{body_html}\n"
        "<script>\n"
        f"{mode_js}\n"
        "</script>\n"
        "</body>\n"
        "</html>\n"
    )

    out_path = Path(args.out) if args.out else default_out_path(course_dir, args.mode, args.exam)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(full_html, encoding="utf-8")

    counts = verify_html(full_html, args.mode)
    size_kb = out_path.stat().st_size / 1024
    size_str = f"{size_kb / 1024:.2f} MB" if size_kb >= 1024 else f"{size_kb:.1f} KB"

    print(f"BUILT {out_path} ({size_str})")
    print(f"Slides embedded: {embedded}" + (f" ({len(missing)} MISSING)" if missing else ""))
    if missing:
        for m in missing:
            print(f"  MISSING: {m}", file=sys.stderr)
    print("Verification counts:")
    for k, v in counts.items():
        print(f"  {k}: {v}")

    if args.clean:
        for p in part_paths:
            try:
                p.unlink()
            except OSError:
                pass
        print(f"Cleaned {len(part_paths)} temp part file(s).")


if __name__ == "__main__":
    main()
