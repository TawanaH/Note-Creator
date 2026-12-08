"""Fast, flexible course material discovery for Note Creator.

Usage:
    python3 discover.py "<course_code>" [exam_type] [--json]

Handles messy real-world course folders:
- Matches "Lecture Notes", "Lecture Slides", "Lectures", "Slides" (case/whitespace insensitive)
- Matches "Assignments", "Labs", "Supplemental", "Past Exams", "Textbook"
- Supports .pdf, .pptx, .md, .txt
- Heuristically identifies review sheets, outlines/syllabi, and past/practice exams
"""

import json
import re
import sys
from pathlib import Path

SUPPORTED_EXTS = {".pdf", ".pptx", ".md", ".txt"}

DIR_ROLES = {
    "lectures": ("lecture notes", "lecture slides", "lectures", "slides", "notes"),
    "assignments": ("assignments", "labs", "tutorials", "deliverables", "homework"),
    "supplemental": ("supplemental", "supplements", "resources", "syllabus", "review", "guides"),
    "past_exams": ("past exams", "exams", "practice exams", "old exams"),
    "textbook": ("textbook", "textbooks", "readings", "books"),
}


def find_course_dir(course_code: str, base: Path = Path("Courses")) -> Path | None:
    as_path = Path(course_code).expanduser()
    if as_path.is_dir():
        return as_path
    norm = re.sub(r"\s+", "", course_code).lower()
    search_bases = [base]
    for fallback in (Path("."), Path("..")):
        if fallback not in search_bases:
            search_bases.append(fallback)
    for b in search_bases:
        if not b.is_dir():
            continue
        direct = b / course_code
        if direct.is_dir():
            return direct
        for child in sorted(b.iterdir()):
            if child.is_dir() and re.sub(r"\s+", "", child.name).lower() == norm:
                return child
    return None


def classify_subdirs(course_dir: Path) -> dict[str, list[Path]]:
    found: dict[str, list[Path]] = {k: [] for k in DIR_ROLES}
    for child in sorted(course_dir.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        low = child.name.strip().lower()
        if low in ("converted", "generated"):
            continue
        for role, aliases in DIR_ROLES.items():
            if low in aliases or any(low.startswith(a) for a in aliases):
                found[role].append(child)
                break
    return found


def natural_sort_key(p: Path):
    s = re.sub(r"\s+", " ", p.name.strip().lower())
    return [int(tok) if tok.isdigit() else tok for tok in re.split(r"(\d+)", s)]


def list_files(dirs: list[Path]) -> list[Path]:
    files: list[Path] = []
    for d in dirs:
        for p in d.rglob("*"):
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in SUPPORTED_EXTS:
                files.append(p)
    return sorted(files, key=natural_sort_key)


def score_review(path: Path, exam_type: str) -> int:
    name = path.stem.lower()
    exam = exam_type.lower()
    if not any(k in name for k in ("review", "guide", "study", "scope", "fe_review", "exam_info")):
        return 0
    if "practice" in name and "exam" in name and "review" not in name and "guide" not in name:
        return 0
    score = 1
    if "final" in exam and any(k in name for k in ("final", "fe_")):
        score += 5
    elif "midterm" in exam and "midterm" in name:
        score += 5
        m_num = re.search(r"(\d+)", exam)
        if m_num and m_num.group(1) in name:
            score += 4
    elif exam in name:
        score += 5
    return score


def is_outline(path: Path) -> bool:
    name = path.stem.lower()
    return any(k in name for k in ("outline", "syllabus", "schedule"))


def is_practice_or_past_exam(path: Path) -> bool:
    if is_outline(path):
        return False
    name = path.stem.lower()
    return ("exam" in name or "midterm" in name or "final" in name) and any(
        k in name for k in ("practice", "past", "sample", "previous", "202", "201", "mock")
    ) and "guide" not in name and "review" not in name


def discover(course_code: str, exam_type: str = "final") -> dict:
    course_dir = find_course_dir(course_code)
    if course_dir is None:
        raise FileNotFoundError(f"Course folder not found under Courses/ for '{course_code}'")

    subdirs = classify_subdirs(course_dir)
    lectures = list_files(subdirs["lectures"])
    assignments = list_files(subdirs["assignments"])
    supplemental = list_files(subdirs["supplemental"])
    past_exams = list_files(subdirs["past_exams"])
    textbook = list_files(subdirs["textbook"])

    # Heuristically classify supplemental files
    review_candidates = sorted(
        [(score_review(p, exam_type), p) for p in supplemental if score_review(p, exam_type) > 0],
        key=lambda t: (-t[0], t[1].name),
    )
    outlines = [p for p in supplemental if is_outline(p)]
    extra_exams = [p for p in supplemental if is_practice_or_past_exam(p) and p not in past_exams]
    all_past_exams = past_exams + extra_exams

    if review_candidates:
        scope_priority = 1
        scope_source = str(review_candidates[0][1])
    elif outlines:
        scope_priority = 2
        scope_source = str(outlines[0])
    else:
        scope_priority = 3
        scope_source = "lecture filenames"

    return {
        "course_code": course_dir.name,
        "course_dir": str(course_dir),
        "exam_type": exam_type,
        "scope_priority": scope_priority,
        "scope_source": scope_source,
        "review_sheets": [str(p) for _, p in review_candidates],
        "outlines": [str(p) for p in outlines],
        "past_exams": [str(p) for p in all_past_exams],
        "counts": {
            "lectures": len(lectures),
            "assignments": len(assignments),
            "supplemental": len(supplemental),
            "past_exams": len(all_past_exams),
            "textbook": len(textbook),
        },
        "lecture_dirs": [str(d) for d in subdirs["lectures"]],
        "lectures": [str(p) for p in lectures],
        "assignments": [str(p) for p in assignments],
        "supplemental": [str(p) for p in supplemental],
        "textbook": [str(p) for p in textbook],
    }


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    if not args:
        print('usage: discover.py "<course_code>" [exam_type] [--json]', file=sys.stderr)
        sys.exit(2)

    course_code = args[0]
    exam_type = args[1] if len(args) > 1 else "final"
    try:
        info = discover(course_code, exam_type)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if "--json" in flags:
        print(json.dumps(info, indent=2))
        return

    c = info["counts"]
    print(f"Course: {info['course_code']} ({info['exam_type']})")
    print(
        f"Found: {c['lectures']} lectures, {c['assignments']} assignments, "
        f"{c['supplemental']} supplemental, {c['past_exams']} past/practice exams, {c['textbook']} textbook files."
    )
    print(f"Scope Priority {info['scope_priority']}: {info['scope_source']}")
    if info["review_sheets"]:
        print("  Review sheets:", ", ".join(Path(p).name for p in info["review_sheets"]))
    if info["outlines"]:
        print("  Outlines:", ", ".join(Path(p).name for p in info["outlines"]))
    if info["past_exams"]:
        print("  Past/practice exams:", ", ".join(Path(p).name for p in info["past_exams"]))
    print("Lectures:")
    for p in info["lectures"]:
        print(f"  - {Path(p).name}")


if __name__ == "__main__":
    main()
