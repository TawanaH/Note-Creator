"""Ultra-fast parallel, cached lecture & supplemental converter for Note Creator.

Usage:
    python3 convert_lectures.py "<course_code>" [--clusters 3] [--force] [--no-extras]

Key performance choices:
1. PyMuPDF (fitz) primary text extractor (~6-7x faster than pdfplumber) with
   automatic visual-slide annotations (`[visual: N images, M drawings]`) so
   subagents never miss diagram-only slides.
2. Zero-dependency .pptx extractor (stdlib zipfile + XML, incl. speaker notes).
3. Direct pass-through for .md / .txt transcripts and guides.
4. Smart mtime cache: skips unchanged files instantly on re-runs.
5. Text-only here: NO eager slide PNGs. Images are rendered lazily in build_guide.py.
6. Emits balanced lecture clusters (by text size) for parallel subagent ingestion.
"""

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from discover import discover

DRAWING_THRESHOLD = 12


def safe_name(p: Path) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", p.stem).strip("_") or "doc"


def extract_pdf_fitz(pdf: Path) -> tuple[str, int]:
    import fitz

    doc = fitz.open(str(pdf))
    parts: list[str] = []
    n_pages = len(doc)
    for i, page in enumerate(doc):
        text = (page.get_text("text") or "").strip()
        n_imgs = len(page.get_images())
        n_draw = len(page.get_drawings())
        tag = ""
        if n_imgs > 0 or n_draw >= DRAWING_THRESHOLD:
            bits = []
            if n_imgs:
                bits.append(f"{n_imgs} img")
            if n_draw >= DRAWING_THRESHOLD:
                bits.append(f"{n_draw} vec")
            tag = f" [visual: {', '.join(bits)}]"
        parts.append(f"## Slide {i + 1}{tag}\n\n{text}")
    doc.close()
    return "\n\n".join(parts).strip(), n_pages


def extract_pdf_pdfplumber(pdf: Path) -> tuple[str, int]:
    import pdfplumber

    parts: list[str] = []
    with pdfplumber.open(str(pdf)) as doc:
        n_pages = len(doc.pages)
        for i, page in enumerate(doc.pages):
            txt = (page.extract_text() or "").strip()
            parts.append(f"## Slide {i + 1}\n\n{txt}")
    return "\n\n".join(parts).strip(), n_pages


def extract_pptx(pptx: Path) -> tuple[str, int]:
    parts: list[str] = []
    with zipfile.ZipFile(pptx, "r") as zf:
        slide_files = sorted(
            [n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)],
            key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)),
        )
        for idx, sfile in enumerate(slide_files, start=1):
            root = ET.fromstring(zf.read(sfile))
            texts = [el.text.strip() for el in root.iter() if el.tag.endswith("}t") and el.text and el.text.strip()]
            has_img = any(el.tag.endswith("}blip") for el in root.iter())
            tag = " [visual: img]" if has_img else ""

            notes_file = f"ppt/notesSlides/notesSlide{idx}.xml"
            note_texts: list[str] = []
            if notes_file in zf.namelist():
                nroot = ET.fromstring(zf.read(notes_file))
                note_texts = [
                    el.text.strip()
                    for el in nroot.iter()
                    if el.tag.endswith("}t") and el.text and el.text.strip() and not el.text.strip().isdigit()
                ]

            body = "\n".join(texts)
            if note_texts:
                body += "\n\n> Speaker notes: " + " ".join(note_texts)
            parts.append(f"## Slide {idx}{tag}\n\n{body.strip()}")
    return "\n\n".join(parts).strip(), len(parts)


def convert_one(src_path: str, out_root: str, force: bool = False) -> tuple[str, str, str, str, int]:
    """Returns (name, status, msg, md_path_str, size_bytes)."""
    src = Path(src_path)
    name = safe_name(src)
    out_dir = Path(out_root) / name
    md_path = out_dir / f"{name}.md"

    if not force and md_path.exists() and md_path.stat().st_size > 0:
        if md_path.stat().st_mtime >= src.stat().st_mtime:
            sz = md_path.stat().st_size
            return (name, "cached", f"{sz} bytes", str(md_path), sz)

    out_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()

    try:
        if ext in (".md", ".txt"):
            text = src.read_text(encoding="utf-8", errors="replace").strip()
            md_path.write_text(text, encoding="utf-8")
            sz = md_path.stat().st_size
            return (name, "ok", f"text copy ({sz} bytes)", str(md_path), sz)

        if ext == ".pptx":
            combined, n_slides = extract_pptx(src)
            md_path.write_text(combined, encoding="utf-8")
            sz = md_path.stat().st_size
            return (name, "ok", f"{n_slides} slides (pptx)", str(md_path), sz)

        if ext == ".pdf":
            combined = ""
            n_pages = 0
            try:
                combined, n_pages = extract_pdf_fitz(src)
            except Exception:
                combined, n_pages = extract_pdf_pdfplumber(src)

            # Check if extracted text is effectively empty (scanned PDF) -> try marker_single
            alnum_chars = sum(ch.isalnum() for ch in re.sub(r"## Slide \d+.*", "", combined))
            if alnum_chars < max(40, n_pages * 10):
                try:
                    subprocess.run(
                        ["marker_single", str(src), "--output_dir", str(out_dir), "--output_format", "markdown"],
                        check=True,
                        capture_output=True,
                        timeout=600,
                    )
                    candidates = [p for p in out_dir.rglob("*.md") if p != md_path]
                    if candidates:
                        combined = candidates[0].read_text(encoding="utf-8", errors="replace")
                        md_path.write_text(combined, encoding="utf-8")
                        sz = md_path.stat().st_size
                        return (name, "ok", f"{n_pages} pages (marker OCR)", str(md_path), sz)
                except Exception:
                    pass  # Keep whatever text fitz/pdfplumber got

            md_path.write_text(combined, encoding="utf-8")
            sz = md_path.stat().st_size
            return (name, "ok", f"{n_pages} slides", str(md_path), sz)

        return (name, "fail", f"unsupported extension {ext}", "", 0)
    except Exception as e:
        return (name, "fail", str(e), "", 0)


def build_clusters(items: list[tuple[str, str, int]], k: int) -> list[list[tuple[str, str, int]]]:
    """Partition ordered lectures into k contiguous balanced clusters by byte size."""
    if not items:
        return []
    k = max(1, min(k, len(items)))
    total = sum(sz for _, _, sz in items)
    target = total / k if k else total
    clusters: list[list[tuple[str, str, int]]] = []
    cur: list[tuple[str, str, int]] = []
    cur_sz = 0
    for idx, item in enumerate(items):
        remaining_items = len(items) - idx
        remaining_slots = k - len(clusters)
        if cur and (cur_sz >= target or remaining_items < remaining_slots) and len(clusters) < k - 1:
            clusters.append(cur)
            cur = []
            cur_sz = 0
        cur.append(item)
        cur_sz += item[2]
    if cur:
        clusters.append(cur)
    return clusters


def main():
    args = sys.argv[1:]
    if not args:
        print('usage: convert_lectures.py "<course_code>" [--clusters 3] [--force] [--no-extras]', file=sys.stderr)
        sys.exit(2)

    course_code = args[0]
    force = "--force" in args
    include_extras = "--no-extras" not in args
    n_clusters = 3
    if "--clusters" in args:
        ci = args.index("--clusters")
        if ci + 1 < len(args):
            n_clusters = max(1, int(args[ci + 1]))

    info = discover(course_code)
    course_dir = Path(info["course_dir"])
    out_root = course_dir / "Converted"
    out_root.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, Path, bool]] = [(p, out_root, True) for p in info["lectures"]]
    if include_extras:
        for p in info["supplemental"]:
            jobs.append((p, out_root / "_supplemental", False))
        for p in info["past_exams"]:
            if p not in info["supplemental"]:
                jobs.append((p, out_root / "_past_exams", False))

    if not jobs:
        print(f"No convertible files found in {course_dir}", file=sys.stderr)
        sys.exit(1)

    workers = min(len(jobs), os.cpu_count() or 4)
    results: dict[str, tuple[str, str, str, str, int]] = {}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        fmap = {ex.submit(convert_one, src, str(dest), force): (src, is_lec) for src, dest, is_lec in jobs}
        for fut in as_completed(fmap):
            src, _ = fmap[fut]
            results[src] = fut.result()

    ok = cached = fail = 0
    lecture_md_items: list[tuple[str, str, int]] = []
    for src, _, is_lec in jobs:
        name, status, msg, md_path, sz = results[src]
        tag = "LEC" if is_lec else "EXT"
        print(f"[{tag} {status.upper():6}] {name}: {msg}")
        if status == "ok":
            ok += 1
        elif status == "cached":
            cached += 1
        else:
            fail += 1
        if is_lec and status in ("ok", "cached") and md_path:
            lecture_md_items.append((name, md_path, sz))

    print(f"\nDONE — converted: {ok}, cached: {cached}, failed: {fail}")

    if lecture_md_items:
        clusters = build_clusters(lecture_md_items, n_clusters)
        print(f"\nSuggested parallel ingestion clusters ({len(clusters)}):")
        for i, cl in enumerate(clusters, start=1):
            kb = sum(sz for _, _, sz in cl) / 1024
            names = ", ".join(n for n, _, _ in cl)
            print(f"  Cluster {i} ({len(cl)} files, {kb:.0f} KB): {names}")

    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
