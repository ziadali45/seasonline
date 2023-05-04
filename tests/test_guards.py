"""Repository guards: hygiene, size, wall-clock and catalogue drift.

These tests encode standing invariants so a future slice cannot quietly
break them: no internal notes or secrets in the tracked tree, modules stay
small, domain code never reads the wall clock, and the README catalogue
line matches the live registries.
"""

import ast
import re
import subprocess
from pathlib import Path

from seasonline.cli_registry import all_verbs
from seasonline.domain_integrity import CHECKS
from seasonline.reports import REPORTS
from seasonline.specs import all_entities

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "seasonline"

FORBIDDEN_TRACKED = (
    re.compile(r"(^|/)(STATE|TODO|PLAN|NOTES|SCRATCH)\.md$"),
    re.compile(r"\.env($|\.)"),
    re.compile(r"\.(log|db|sqlite3?|pyc)$"),
    re.compile(r"(^|/)(\.venv|__pycache__|htmlcov|dist|build)/"),
    re.compile(r"\.egg-info/"),
)


def test_tracked_tree_hygiene() -> None:
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
        check=True,
    ).stdout.splitlines()
    assert tracked, "git ls-files returned nothing"
    offenders = [
        path for path in tracked
        if path != ".env.example"
        and any(pattern.search(path) for pattern in FORBIDDEN_TRACKED)
    ]
    assert offenders == []


def test_module_sizes() -> None:
    sizes = {}
    for path in sorted(SRC.glob("*.py")):
        nonblank = sum(
            1 for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
        sizes[path.name] = nonblank
    assert max(sizes.values()) <= 500, sizes
    ordered = sorted(sizes.values())
    p90 = ordered[int(0.9 * (len(ordered) - 1))]
    assert p90 <= 260, f"module p90 {p90} over 260: {sizes}"


def test_no_assert_or_type_ignore_in_src() -> None:
    offenders = []
    for path in sorted(SRC.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assert):
                offenders.append(f"{path.name}:{node.lineno} assert")
        if "type: ignore" in path.read_text(encoding="utf-8"):
            offenders.append(f"{path.name} type: ignore")
    assert offenders == []


WALL_CLOCK = ("datetime.now", "date.today", "time.time", "utcnow")


def test_domain_never_reads_wall_clock() -> None:
    offenders = []
    for path in sorted(SRC.glob("*.py")):
        if path.name in ("cli.py", "observability.py"):
            continue  # CLI timestamps audit rows; logs timestamp themselves
        text = path.read_text(encoding="utf-8")
        for needle in WALL_CLOCK:
            if needle in text:
                offenders.append(f"{path.name}: {needle}")
    assert offenders == []


def test_readme_catalogue_counts_match_registries() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(
        r"(\d+) entities, (\d+) reports, (\d+) integrity checks, "
        r"(\d+) commands\.",
        readme,
    )
    assert match is not None, "canonical catalogue line missing"
    assert tuple(int(group) for group in match.groups()) == (
        len(all_entities()), len(REPORTS), len(CHECKS), len(all_verbs()),
    )
