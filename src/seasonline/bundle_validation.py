"""Bundle validation and import planning.

Split from ``bundle_views``: row-level validation against the
entity specs and the dependency-ordered import plan live here,
while manifest, paging and the rolled-back dry run stay there.
Structural defects refuse typed; row-level defects return as data
with stable codes.  ``bundle_views`` re-exports these names so
callers keep one import home, and nothing here writes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from seasonline import portability
from seasonline.errors import refuse_input_if
from seasonline.import_validation import (
    FieldSpec,
    check_bundle_compatibility,
    duplicate_natural_keys,
    validate_rows,
)
from seasonline.repository import Repository
from seasonline.specs import Entity, all_entities, dependency_order

_KIND_MAP = {"text": "str", "choice": "str", "date": "str", "time": "str",
             "int": "int", "cents": "int", "ref": "int", "bool": "int"}
_ROW_META = ("id", "status", "created_at", "updated_at")


def _field_specs(spec: Entity) -> tuple[FieldSpec, ...]:
    """Validation shape for one entity's exported rows.

    Derived totals travel in the bundle and are restored verbatim, so
    they validate as optional integers; writable required fields must be
    present.  Booleans are stored (and exported) as 0/1 integers.
    """
    field_declared = [FieldSpec(field_item.name, _KIND_MAP[field_item.kind],
                          required=field_item.required and not field_item.derived)
                for field_item in spec.fields]
    field_meta = [FieldSpec("id", "int"), FieldSpec("status", "str"),
            FieldSpec("created_at", "str", required=False),
            FieldSpec("updated_at", "str", required=False)]
    return tuple(field_meta + field_declared)


def _row_problems(spec: Entity, rows: Sequence[object],
                  known_ids: Mapping[str, set[int]]) -> list[dict[str, Any]]:
    row_problems = [{"entity": row_p.entity, "index": row_p.row_index, "field": row_p.field,
              "code": row_p.code, "message": row_p.message}
             for row_p in validate_rows(spec.name, rows, _field_specs(spec))]
    seen_ids: set[int] = set()
    for row_index, row_row in enumerate(rows):
        if not isinstance(row_row, Mapping):
            continue
        row_problems.extend(_semantic_problems(spec, row_index, row_row, seen_ids, known_ids))
    for row_unique in spec.unique:
        row_dict_rows = [row_row for row_row in rows if isinstance(row_row, Mapping)
                     and all(row_row.get(row_name) is not None for row_name in row_unique)]
        for row_dup in duplicate_natural_keys(spec.name, row_dict_rows, row_unique):
            row_problems.append({"entity": spec.name, "index": row_dup.indices[0],
                          "field": ",".join(row_unique), "code": "duplicate_unique",
                          "message": f"{spec.name} {row_unique}={row_dup.key} repeated"})
    return row_problems


def _semantic_problems(spec: Entity, index: int, row: Mapping[str, Any],
                       seen_ids: set[int],
                       known_ids: Mapping[str, set[int]]) -> list[dict[str, Any]]:
    semantic_out: list[dict[str, Any]] = []

    def add(field: str, code: str, message: str) -> None:
        semantic_out.append({"entity": spec.name, "index": index, "field": field,
                    "code": code, "message": message})

    semantic_row_id = row.get("id")
    if type(semantic_row_id) is int:
        if semantic_row_id < 1:
            add("id", "id_nonpositive", f"{spec.name}[{index}].id {semantic_row_id}")
        if semantic_row_id in seen_ids:
            add("id", "id_duplicate", f"{spec.name} id {semantic_row_id} twice")
        seen_ids.add(semantic_row_id)
    status = row.get("status")
    if isinstance(status, str) and status not in spec.statuses:
        add("status", "status_unknown",
            f"{spec.name}[{index}] status {status!r} not in {spec.statuses}")
    for item in spec.fields:
        value = row.get(item.name)
        if value is None:
            continue
        if item.kind == "choice" and isinstance(value, str) \
                and value not in item.choices:
            add(item.name, "field_choice",
                f"{spec.name}[{index}].{item.name} {value!r} not a choice")
        if item.kind == "bool" and type(value) is int and value not in (0, 1):
            add(item.name, "field_bool",
                f"{spec.name}[{index}].{item.name} {value} not 0/1")
        if type(value) is int and ((item.minimum is not None and value < item.minimum)
                                   or (item.maximum is not None
                                       and value > item.maximum)):
            add(item.name, "field_range",
                f"{spec.name}[{index}].{item.name}={value} outside "
                f"{item.minimum}..{item.maximum}")
        if item.kind == "ref" and type(value) is int:
            semantic_targets = known_ids.get(item.ref, set())
            if semantic_targets and value not in semantic_targets:
                add(item.name, "ref_dangling",
                    f"{spec.name}[{index}].{item.name}={value} not in {item.ref}")
    return semantic_out


def validate_bundle_data(bundle: dict[str, Any], *, current_schema: int,
                         existing_ids: Mapping[str, set[int]] | None = None) -> dict[str, Any]:
    """Judge a bundle without writing: every row problem, aggregated.

    A reference is dangling only when its target is known to be absent:
    ids carried by the bundle plus ``existing_ids`` from the live store.
    When neither source knows the target entity, the reference is left
    for the import savepoint to judge against the real tables.
    """
    validate_validated_tables = portability.bundle_tables(bundle)
    validate_compat = check_bundle_compatibility(
        bundle.get("schema_version"), current_version=current_schema,
        oldest_supported=1)
    validate_known: dict[str, set[int]] = {name: set(validate_ids) for name, validate_ids in
                                  (existing_ids or {}).items()}
    for name, rows in validate_validated_tables.items():
        refuse_input_if(not isinstance(rows, list), "bundle_tables",
                        f"bundle table {name} is not a list")
        validate_known.setdefault(name, set()).update(
            int(validate_row["id"]) for validate_row in rows
            if isinstance(validate_row, Mapping) and type(validate_row.get("id")) is int)
    validate_problems: list[dict[str, Any]] = []
    validate_counts: dict[str, int] = {}
    for validated_spec in dependency_order():
        rows = validate_validated_tables.get(validated_spec.name) or []
        validate_counts[validated_spec.name] = len(rows)
        validate_problems.extend(_row_problems(validated_spec, rows, validate_known))
    validate_problems.sort(key=lambda p: (str(p["entity"]), int(p["index"]), str(p["field"])))
    return {"ok": not validate_problems, "format": bundle.get("format"),
            "schema_version": validate_compat.bundle_version,
            "versions_behind": validate_compat.versions_behind,
            "verdict": validate_compat.verdict, "entities": validate_counts,
            "rows": sum(validate_counts.values()), "problems": validate_problems,
            "problem_count": len(validate_problems)}


def live_ids(repo: Repository) -> dict[str, set[int]]:
    """Every live row id per entity, one UNION ALL catalogue scan."""
    live_parts = [(f"SELECT '{live_spec.name}' AS entity, id FROM \"{live_spec.table}\"", ())
             for live_spec in all_entities()]
    live_known: dict[str, set[int]] = {live_spec.name: set() for live_spec in all_entities()}
    for live_row in repo.store.union_rows(live_parts):
        live_known[str(live_row["entity"])].add(int(str(live_row["id"])))
    return live_known


def validate_bundle_file(repo: Repository, path: Path) -> dict[str, Any]:
    """Validate a bundle file against specs and live reference targets."""
    return validate_bundle_data(
        portability.read_bundle(path),
        current_schema=repo.store.schema_version(),
        existing_ids=live_ids(repo))


def plan_bundle_data(bundle: dict[str, Any], *, current_schema: int,
                     existing_ids: Mapping[str, set[int]] | None = None) -> dict[str, Any]:
    """The import an operator would get, described before it runs.

    Steps follow dependency order (parents before children); each step
    names its row count, the id range its rows would remap into when
    imported into an empty store, and how many references it carries
    into each parent entity.  Validation problems ride along per step
    so a partial import is predictable, never a surprise.
    """
    from seasonline.import_validation import plan_id_remap

    plan_planned_tables = portability.bundle_tables(bundle)
    plan_verdict = validate_bundle_data(bundle, current_schema=current_schema,
                                   existing_ids=existing_ids)
    plan_remap = plan_id_remap({plan_name: [plan_row for plan_row in rows
                                  if isinstance(plan_row, Mapping)
                                  and type(plan_row.get("id")) is int]
                           for plan_name, rows in plan_planned_tables.items()
                           if isinstance(rows, list)})
    plan_problem_counts: dict[str, int] = {}
    for plan_problem in plan_verdict["problems"]:
        plan_key = str(plan_problem["entity"])
        plan_problem_counts[plan_key] = plan_problem_counts.get(plan_key, 0) + 1
    plan_steps: list[dict[str, Any]] = []
    for plan_position, plan_spec in enumerate(dependency_order(), start=1):
        rows = plan_planned_tables.get(plan_spec.name) or []
        references: dict[str, int] = {}
        for plan_item in plan_spec.fields:
            if plan_item.kind == "ref":
                plan_carried = sum(1 for plan_row in rows if isinstance(plan_row, Mapping)
                              and plan_row.get(plan_item.name) is not None)
                if plan_carried:
                    references[plan_item.ref] = references.get(plan_item.ref, 0) + plan_carried
        mapped = sorted(plan_remap.get(plan_spec.name, {}).values())
        plan_steps.append({"step": plan_position, "entity": plan_spec.name,
                      "rows": len(rows), "problems": plan_problem_counts.get(plan_spec.name, 0),
                      "references": references,
                      "remapped_id_range": [mapped[0], mapped[-1]] if mapped else None,
                      "savepoints": len(rows)})
    plan_total_rows = sum(plan_step["rows"] for plan_step in plan_steps)
    return {"ok": plan_verdict["ok"], "schema_version": plan_verdict["schema_version"],
            "verdict": plan_verdict["verdict"], "steps": plan_steps,
            "entities_with_rows": sum(1 for plan_step in plan_steps if plan_step["rows"]),
            "total_rows": plan_total_rows, "total_savepoints": plan_total_rows,
            "expected_audit_rows": plan_total_rows,
            "problem_count": plan_verdict["problem_count"],
            "partial_predicted": bool(plan_verdict["problem_count"])}


def plan_bundle_file(repo: Repository, path: Path) -> dict[str, Any]:
    """Plan a bundle file against the live store's reference targets."""
    return plan_bundle_data(portability.read_bundle(path),
                            current_schema=repo.store.schema_version(),
                            existing_ids=live_ids(repo))


