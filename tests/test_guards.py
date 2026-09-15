"""Repository guards: hygiene, size, wall-clock and catalogue drift.

These tests encode standing invariants so a future slice cannot quietly
break them: no internal notes or secrets in the tracked tree, modules stay
small, domain code never reads the wall clock, and the README catalogue
line matches the live registries.
"""

import ast
import io
import itertools
import re
import subprocess
import tokenize
from pathlib import Path

from seasonline.cli_registry import all_verbs
from seasonline.domain_integrity import CHECKS
from seasonline.reports import REPORTS
from seasonline.specs import all_entities

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "seasonline"

FORBIDDEN_TRACKED = (re.compile(r"(^|/)(STATE|TODO|PLAN|NOTES|SCRATCH)\.md$"),
    re.compile(r"\.env($|\.)"), re.compile(r"\.(log|db|sqlite3?|pyc)$"),
    re.compile(r"(^|/)(\.venv|__pycache__|htmlcov|dist|build)/"), re.compile(r"\.egg-info/"),
)


def test_tracked_tree_hygiene() -> None:
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
        check=True,).stdout.splitlines()
    assert tracked, "git ls-files returned nothing"
    tracked_offenders = [tracked_path for tracked_path in tracked
        if tracked_path != ".env.example"
        and any(pattern.search(tracked_path) for pattern in FORBIDDEN_TRACKED)]
    assert tracked_offenders == []


def test_module_sizes() -> None:
    module_sizes = {}
    for module_path in sorted(SRC.glob("*.py")):
        nonblank = sum(1 for module_line in module_path.read_text(encoding="utf-8").splitlines()
            if module_line.strip())
        module_sizes[module_path.name] = nonblank
    assert max(module_sizes.values()) <= 500, module_sizes
    module_ordered = sorted(module_sizes.values())
    p90 = module_ordered[int(0.9 * (len(module_ordered) - 1))]
    assert p90 <= 260, f"module p90 {p90} over 260: {module_sizes}"


def test_no_assert_or_type_ignore_in_src() -> None:
    assert_offenders = []
    for no_path in sorted(SRC.glob("*.py")):
        no_tree = ast.parse(no_path.read_text(encoding="utf-8"))
        for node in ast.walk(no_tree):
            if isinstance(node, ast.Assert):
                assert_offenders.append(f"{no_path.name}:{node.lineno} assert")
        if "type: ignore" in no_path.read_text(encoding="utf-8"):
            assert_offenders.append(f"{no_path.name} type: ignore")
    assert assert_offenders == []


WALL_CLOCK = ("datetime.now", "date.today", "time.time", "utcnow")


def test_domain_never_reads_wall_clock() -> None:
    clock_offenders = []
    for domain_path in sorted(SRC.glob("*.py")):
        if domain_path.name in ("cli.py", "observability.py"):
            continue  # CLI timestamps audit rows; logs timestamp themselves
        text = domain_path.read_text(encoding="utf-8")
        for needle in WALL_CLOCK:
            if needle in text:
                clock_offenders.append(f"{domain_path.name}: {needle}")
    assert clock_offenders == []


def test_readme_catalogue_counts_match_registries() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(r"(\d+) entities, (\d+) reports, (\d+) integrity checks, "
        r"(\d+) commands\.", readme,
    )
    assert match is not None, "canonical catalogue line missing"
    assert tuple(int(readme_group) for readme_group in match.groups()) == (
        len(all_entities()), len(REPORTS), len(CHECKS), len(all_verbs()),)


READ_CALLS = {"query", "query_one", "scalar", "get", "get_many", "list_rows", "count", "find"}


def _is_store_receiver(node: ast.expr) -> bool:
    """True for repo/store receivers; dict.get in a loop is not a query."""
    if isinstance(node, ast.Name):
        return node.id in ("repo", "store")
    if isinstance(node, ast.Attribute):
        return node.attr in ("store", "repo")
    return False


def test_no_queries_in_loops() -> None:
    """N+1 guard: read calls inside a loop body over domain modules.

    The iterable expression itself may query once; reads per iteration may
    not.  Writes in loops (transitions with per-row audit) are allowed.
    """
    loop_offenders = []
    # Portability export iterates the fixed entity catalogue (one query per
    # table by construction), not data rows, so it is out of scope here.
    modules = [*sorted(SRC.glob("domain_*.py")), SRC / "reports.py", SRC / "seed.py"]
    for no_path in modules:
        no_tree = ast.parse(no_path.read_text(encoding="utf-8"))
        for node in ast.walk(no_tree):
            if not isinstance(node, (ast.For, ast.While)):
                continue
            header = node.iter if isinstance(node, ast.For) else node.test
            header_calls = {id(sub) for sub in ast.walk(header)
                if isinstance(sub, ast.Call)}
            for statement in node.body:
                for sub in ast.walk(statement):
                    if (isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Attribute)
                        and sub.func.attr in READ_CALLS
                        and _is_store_receiver(sub.func.value)
                        and id(sub) not in header_calls):
                        loop_offenders.append(
                            f"{no_path.name}:{sub.lineno} {sub.func.attr} in loop")
    assert loop_offenders == []


def test_verb_registry_roles_and_handlers() -> None:
    from seasonline.cli_handlers import HANDLERS
    from seasonline.cli_registry import ROLES

    verbs = all_verbs()
    verb_names = [verb.name for verb in verbs]
    assert len(verb_names) == len(set(verb_names)), "duplicate verb names"
    for verb in verbs:
        assert verb.role in ROLES, verb
        assert verb.summary.strip(), verb
        if verb.handler:
            assert verb.handler in HANDLERS or verb.handler in {
                "init", "health", "metrics_serve", "seed_demo", "export",
                "import", "backup", "restore", "audit_verify", "audit_list", "commands",
            }, f"{verb.name} handler {verb.handler} unbound"


def test_spec_registry_sanity() -> None:
    entities = all_entities()
    spec_names = {entity.name for entity in entities}
    assert len(spec_names) == len(entities) == 38
    for entity in entities:
        assert entity.statuses, entity.name
        assert len(set(entity.statuses)) == len(entity.statuses)
        for source, targets in entity.transitions.items():
            assert source in entity.statuses, (entity.name, source)
            assert set(targets) <= set(entity.statuses), (entity.name, targets)
        for spec_item in entity.fields:
            if spec_item.kind == "ref":
                assert spec_item.ref in spec_names, (entity.name, spec_item.name, spec_item.ref)
            if spec_item.derived:
                assert not spec_item.required, (entity.name, spec_item.name)
        for unique in entity.unique:
            declared = {spec_item.name for spec_item in entity.fields}
            assert set(unique) <= declared, (entity.name, unique)


def test_commands_index_matches_registry() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "generate_commands", ROOT / "scripts" / "generate_commands.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    assert committed == module.render()


def test_atomic_actions_registered_and_unique() -> None:
    """Every @atomic domain write registers one audit action name; the
    remaining explicit transaction blocks are the waitlist response
    (expiry committed before its refusal), bundle import and the
    repository write primitives;
    every domain sweep runs under @atomic instead."""
    import re
    from pathlib import Path

    from seasonline import cli_handlers, seed  # noqa: F401  (register atomic actions)
    from seasonline.repository import ATOMIC_ACTIONS

    declared: list[str] = []
    explicit: dict[str, int] = {}
    for atomic_path in sorted(Path("src/seasonline").glob("*.py")):
        text = atomic_path.read_text(encoding="utf-8")
        declared.extend(re.findall(r'@atomic\("([^"]+)"[,)]', text))
        atomic_count = text.count("with repo.store.transaction():")
        if atomic_count:
            explicit[atomic_path.name] = atomic_count
    assert len(declared) == len(set(declared)) >= 40
    assert set(declared) <= set(ATOMIC_ACTIONS)
    assert explicit == {
        "domain_operations.py": 1, "portability.py": 1, "repository.py": 1,
    }


def test_duplication_filter_skips_parenthesized_imports(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "check_duplication", ROOT / "scripts" / "check_duplication.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sample = tmp_path / "sample.py"
    sample.write_text(
        "from pkg import (\n    ACTOR,\n    AT,\n)\nvalue = ACTOR\n",
        encoding="utf-8")
    assert module.filtered_lines(sample) == ["value = ACTOR"]


def test_season_name_shape_is_shared_by_season_scoped_entities() -> None:
    from seasonline.specs import SEASON_NAME, entity

    assert [field.name for field in SEASON_NAME] == ["season_id", "name"]
    assert SEASON_NAME[0].ref == "season" and SEASON_NAME[0].required
    for scoped_entity in ("division", "fee-schedule", "award"):
        opening_fields = entity(scoped_entity).fields[:2]
        assert [field.name for field in opening_fields] == [
            "season_id", "name"]
        assert opening_fields[0].ref == "season"
        assert opening_fields[1].required


def test_invoice_plan_verbs_share_count_and_first_due_shape() -> None:
    from seasonline.cli_registry import all_verbs
    from seasonline.cli_verb_types import INVOICE_COUNT_FIRST_DUE

    shared_names = [arg.name for arg in INVOICE_COUNT_FIRST_DUE]
    assert shared_names == ["invoice_id", "count", "first_due"]
    plan_verbs = {verb.name: verb for verb in all_verbs()
                  if verb.name.startswith("invoice plan")
                  or verb.name == "invoice instalment-plan"}
    assert set(plan_verbs) == {"invoice instalment-plan",
                               "invoice plan-status",
                               "invoice plan-reschedule"}
    for plan_verb in plan_verbs.values():
        opening_args = [arg.name for arg in plan_verb.args[:3]]
        assert opening_args == shared_names


def test_no_bottom_of_file_imports_in_src() -> None:
    no_offenders = [no_path.name for no_path in SRC.glob("*.py")
                 if "noqa: E402" in no_path.read_text(encoding="utf-8")]
    assert no_offenders == []


def test_no_imports_after_all_in_src() -> None:
    """Imports live in the top block, never stranded below ``__all__``."""
    stranded: list[str] = []
    for guard_path in sorted(SRC.glob("*.py")):
        seen_all = False
        for guard_node in ast.parse(
                guard_path.read_text(encoding="utf-8")).body:
            if isinstance(guard_node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == "__all__"
                    for target in guard_node.targets):
                seen_all = True
            elif seen_all and isinstance(
                    guard_node, (ast.Import, ast.ImportFrom)):
                stranded.append(f"{guard_path.name}:{guard_node.lineno}")
    assert stranded == []


def test_latest_changelog_counts_match_registries() -> None:
    """Changelog counts describe their release; README describes now.

    Entities/reports/checks are catalogue-stable, so the latest entry
    must match them exactly.  Commands only grow between releases, so
    the latest entry may lag the live registry but never exceed it;
    the release entry itself is written with the exact live count and
    the README canonical line is guarded exact by the test above.
    """
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    latest = re.search(r"^## \S+ —", changelog, re.MULTILINE)
    assert latest is not None
    latest_counts = re.search(
        r"\((\d+) commands; (\d+) entities, (\d+) reports, (\d+) checks\)",
        changelog[latest.start():],
    )
    assert latest_counts is not None, "latest changelog entry lacks catalogue counts"
    commands, entities, reports, checks = (int(g) for g in latest_counts.groups())
    assert (entities, reports, checks) == (
        len(all_entities()), len(REPORTS), len(CHECKS),
    )
    assert commands <= len(all_verbs())


# Formatting-artifact ratchet: spacing slips left by bulk edits
# (``a,b`` with no space, ``f( x``, ``x )``) and blank runs of
# three or more where a definition was lost.  Counts are the
# measured remainder after the cleanup batches; they may only
# fall -- a slice that touches a listed file fixes its slips
# and lowers the baseline in the same commit.
ARTIFACT_BASELINE = {"comma_nospace": 0, "open_space": 0,
                     "close_space": 0, "blank_runs": 0}


def _artifact_counts() -> dict[str, int]:
    """Token-level spacing artifacts across src and tests.

    Tokenising keeps commas inside strings and docstrings out
    of the count; only real punctuation adjacency is judged.
    """
    artifact_counts = dict.fromkeys(ARTIFACT_BASELINE, 0)
    paths = sorted(SRC.glob("*.py")) + sorted((ROOT / "tests").glob("*.py"))
    for artifact_path in paths:
        tokens = list(tokenize.tokenize(
            io.BytesIO(artifact_path.read_bytes()).readline))
        for first, second in itertools.pairwise(tokens):
            if first.end[0] != second.start[0]:
                continue
            gap = second.start[1] - first.end[1]
            if (first.string == "," and gap == 0 and second.type in
                    (tokenize.NAME, tokenize.NUMBER, tokenize.STRING)):
                artifact_counts["comma_nospace"] += 1
            elif (first.string in ("(", "[", "{") and gap > 0
                    and second.string not in (")", "]", "}")):
                artifact_counts["open_space"] += 1
            elif (second.string in (")", "]", "}") and gap > 0
                    and first.string not in ("(", "[", "{")):
                artifact_counts["close_space"] += 1
        blank_run = 0
        for artifact_line in artifact_path.read_text(encoding="utf-8").splitlines():
            blank_run = blank_run + 1 if not artifact_line.strip() else 0
            if blank_run == 3:
                artifact_counts["blank_runs"] += 1
    return artifact_counts


def test_formatting_artifacts_do_not_grow() -> None:
    measured = _artifact_counts()
    over = {kind: (measured[kind], ARTIFACT_BASELINE[kind])
            for kind in ARTIFACT_BASELINE
            if measured[kind] > ARTIFACT_BASELINE[kind]}
    assert over == {}, f"formatting artifacts grew: {over}"


def test_board_prefixes_are_unique() -> None:
    """No two board modules share a class prefix.

    A shared prefix makes imports ambiguous (two distinct
    boards answering to the same class name) and inflates
    duplicated declaration lines; each board owns its prefix.
    """
    seen: dict[str, str] = {}
    collisions: dict[str, list[str]] = {}
    for path in sorted(SRC.glob("*.py")):
        for match in re.finditer(r"^class (\w+)Board\(NamedTuple\)",
                                 path.read_text(encoding="utf-8"),
                                 re.MULTILINE):
            prefix = match.group(1)
            if prefix in seen:
                collisions.setdefault(prefix, [seen[prefix]]).append(path.name)
            seen[prefix] = path.name
    assert collisions == {}, f"board prefix collisions: {collisions}"
