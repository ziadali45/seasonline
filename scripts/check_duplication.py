#!/usr/bin/env python3
"""Measure code duplication; ceilings ratchet down only.

Definition (standard filter): a line counts when, stripped, it is non-empty
and not a pure closer (``)``, ``]``, ``}`` and combinations), not a
docstring fence, and not an import statement.  Reported: filtered duplicate
line percentage, extra duplicated lines (occurrences beyond the first),
repeated 6-line blocks (distinct blocks seen more than once), and
near-duplicate file pairs whose filtered line sets have Jaccard >= 0.80.

Usage: check_duplication.py [--check] [roots...]
``--check`` exits 1 when any metric exceeds its ceiling below.  Ceilings are
set at first measurement and only ever lowered as conversion work lands.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

# Set at first measurement (round 1); ratchet down only, never raise.
CEILINGS = {
    "filtered_percent": 10.0,
    "extra_lines": 1090,
    "repeated_blocks": 0,
    "near_duplicate_pairs": 0,
}

_CLOSERS = {")", "]", "}", "),", "],", "},", "))", "]))", "...", "pass"}


def filtered_lines(path: Path) -> list[str]:
    lines: list[str] = []
    in_docstring = False
    in_import = False  # inside a parenthesized import statement
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith(('"""', "'''")):
            if line.count('"""') + line.count("'''") == 1:
                in_docstring = not in_docstring
            continue
        if in_import:
            in_import = not line.endswith(")")
            continue
        if in_docstring or not line or line in _CLOSERS:
            continue
        if line.startswith(("import ", "from ")) and " import " in f" {line} ":
            in_import = line.endswith("(")
            continue
        if line.startswith("#"):
            continue
        lines.append(" ".join(line.split()))
    return lines


def measure(roots: list[Path]) -> dict[str, float]:
    files = sorted(
        path for root in roots for path in root.rglob("*.py")
        if "__pycache__" not in path.parts
    )
    per_file = {path: filtered_lines(path) for path in files}
    counts: Counter[str] = Counter()
    for lines in per_file.values():
        counts.update(lines)
    total = sum(counts.values())
    extra = sum(count - 1 for count in counts.values() if count > 1)
    blocks: Counter[tuple[str, ...]] = Counter()
    for lines in per_file.values():
        for index in range(len(lines) - 5):
            blocks[tuple(lines[index:index + 6])] += 1
    repeated = sum(1 for count in blocks.values() if count > 1)
    sets = {path: set(lines) for path, lines in per_file.items() if lines}
    near = 0
    paths = sorted(sets)
    for index, left in enumerate(paths):
        for right in paths[index + 1:]:
            union = sets[left] | sets[right]
            if union and len(sets[left] & sets[right]) / len(union) >= 0.80:
                near += 1
    return {
        "files": len(files),
        "filtered_lines": total,
        "filtered_percent": round(100.0 * extra / total, 2) if total else 0.0,
        "extra_lines": extra,
        "repeated_blocks": repeated,
        "near_duplicate_pairs": near,
    }


def main(argv: list[str]) -> int:
    check = "--check" in argv
    roots = [Path(arg) for arg in argv if not arg.startswith("--")]
    if not roots:
        roots = [Path("src"), Path("tests")]
    result = measure(roots)
    for key, value in result.items():
        ceiling = CEILINGS.get(key)
        suffix = f" (ceiling {ceiling})" if ceiling is not None else ""
        print(f"{key}: {value}{suffix}")
    if check:
        breached = [
            key for key, ceiling in CEILINGS.items() if result[key] > ceiling
        ]
        if breached:
            print(f"duplication ceilings breached: {', '.join(breached)}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
