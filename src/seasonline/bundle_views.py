"""Read-only bundle inspection: validate, plan, manifest and paging.

A bundle is evidence before it is state: these views judge a bundle file
(or the live tables, for paging) without writing, so an operator can see
every row problem, the dependency order an import would follow, and the
exact counts a file carries before any savepoint opens.  Structural
defects (wrong format, unknown entity, future schema) refuse typed;
row-level defects return as data with stable codes, mirroring the
per-row partial reporting of the import itself.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import suppress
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
    declared = [FieldSpec(item.name, _KIND_MAP[item.kind],
                          required=item.required and not item.derived)
                for item in spec.fields]
    meta = [FieldSpec("id", "int"), FieldSpec("status", "str"),
            FieldSpec("created_at", "str", required=False),
            FieldSpec("updated_at", "str", required=False)]
    return tuple(meta + declared)


def _row_problems(spec: Entity, rows: Sequence[object],
                  known_ids: Mapping[str, set[int]]) -> list[dict[str, Any]]:
    problems = [{"entity": p.entity, "index": p.row_index, "field": p.field,
              "code": p.code, "message": p.message}
             for p in validate_rows(spec.name, rows, _field_specs(spec))]
    seen_ids: set[int] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            continue
        problems.extend(_semantic_problems(spec, index, row, seen_ids, known_ids))
    for unique in spec.unique:
        dict_rows = [row for row in rows if isinstance(row, Mapping)
                     and all(row.get(name) is not None for name in unique)]
        for dup in duplicate_natural_keys(spec.name, dict_rows, unique):
            problems.append({"entity": spec.name, "index": dup.indices[0],
                          "field": ",".join(unique), "code": "duplicate_unique",
                          "message": f"{spec.name} {unique}={dup.key} repeated"})
    return problems


def _semantic_problems(spec: Entity, index: int, row: Mapping[str, Any],
                       seen_ids: set[int],
                       known_ids: Mapping[str, set[int]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(field: str, code: str, message: str) -> None:
        out.append({"entity": spec.name, "index": index, "field": field,
                    "code": code, "message": message})

    row_id = row.get("id")
    if type(row_id) is int:
        if row_id < 1:
            add("id", "id_nonpositive", f"{spec.name}[{index}].id {row_id}")
        if row_id in seen_ids:
            add("id", "id_duplicate", f"{spec.name} id {row_id} twice")
        seen_ids.add(row_id)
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
            targets = known_ids.get(item.ref, set())
            if targets and value not in targets:
                add(item.name, "ref_dangling",
                    f"{spec.name}[{index}].{item.name}={value} not in {item.ref}")
    return out


def validate_bundle_data(bundle: dict[str, Any], *, current_schema: int,
                         existing_ids: Mapping[str, set[int]] | None = None
                         ) -> dict[str, Any]:
    """Judge a bundle without writing: every row problem, aggregated.

    A reference is dangling only when its target is known to be absent:
    ids carried by the bundle plus ``existing_ids`` from the live store.
    When neither source knows the target entity, the reference is left
    for the import savepoint to judge against the real tables.
    """
    validated_tables = portability.bundle_tables(bundle)
    compat = check_bundle_compatibility(
        bundle.get("schema_version"), current_version=current_schema,
        oldest_supported=1)
    known: dict[str, set[int]] = {name: set(ids) for name, ids in
                                  (existing_ids or {}).items()}
    for name, rows in validated_tables.items():
        refuse_input_if(not isinstance(rows, list), "bundle_tables",
                        f"bundle table {name} is not a list")
        known.setdefault(name, set()).update(
            int(row["id"]) for row in rows
            if isinstance(row, Mapping) and type(row.get("id")) is int)
    problems: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for spec in dependency_order():
        rows = validated_tables.get(spec.name) or []
        counts[spec.name] = len(rows)
        problems.extend(_row_problems(spec, rows, known))
    problems.sort(key=lambda p: (str(p["entity"]), int(p["index"]), str(p["field"])))
    return {"ok": not problems, "format": bundle.get("format"),
            "schema_version": compat.bundle_version,
            "versions_behind": compat.versions_behind,
            "verdict": compat.verdict, "entities": counts,
            "rows": sum(counts.values()), "problems": problems,
            "problem_count": len(problems)}



def live_ids(repo: Repository) -> dict[str, set[int]]:
    """Every live row id per entity, one UNION ALL catalogue scan."""
    parts = [(f"SELECT '{spec.name}' AS entity, id FROM \"{spec.table}\"", ())
             for spec in all_entities()]
    known: dict[str, set[int]] = {spec.name: set() for spec in all_entities()}
    for row in repo.store.union_rows(parts):
        known[str(row["entity"])].add(int(str(row["id"])))
    return known


def validate_bundle_file(repo: Repository, path: Path) -> dict[str, Any]:
    """Validate a bundle file against specs and live reference targets."""
    return validate_bundle_data(
        portability.read_bundle(path),
        current_schema=repo.store.schema_version(),
        existing_ids=live_ids(repo))


def plan_bundle_data(bundle: dict[str, Any], *, current_schema: int,
                     existing_ids: Mapping[str, set[int]] | None = None
                     ) -> dict[str, Any]:
    """The import an operator would get, described before it runs.

    Steps follow dependency order (parents before children); each step
    names its row count, the id range its rows would remap into when
    imported into an empty store, and how many references it carries
    into each parent entity.  Validation problems ride along per step
    so a partial import is predictable, never a surprise.
    """
    from seasonline.import_validation import plan_id_remap

    planned_tables = portability.bundle_tables(bundle)
    verdict = validate_bundle_data(bundle, current_schema=current_schema,
                                   existing_ids=existing_ids)
    remap = plan_id_remap({name: [row for row in rows
                                  if isinstance(row, Mapping)
                                  and type(row.get("id")) is int]
                           for name, rows in planned_tables.items()
                           if isinstance(rows, list)})
    problem_counts: dict[str, int] = {}
    for problem in verdict["problems"]:
        key = str(problem["entity"])
        problem_counts[key] = problem_counts.get(key, 0) + 1
    steps: list[dict[str, Any]] = []
    for position, spec in enumerate(dependency_order(), start=1):
        rows = planned_tables.get(spec.name) or []
        references: dict[str, int] = {}
        for item in spec.fields:
            if item.kind == "ref":
                carried = sum(1 for row in rows if isinstance(row, Mapping)
                              and row.get(item.name) is not None)
                if carried:
                    references[item.ref] = references.get(item.ref, 0) + carried
        mapped = sorted(remap.get(spec.name, {}).values())
        steps.append({"step": position, "entity": spec.name,
                      "rows": len(rows), "problems": problem_counts.get(spec.name, 0),
                      "references": references,
                      "remapped_id_range": [mapped[0], mapped[-1]] if mapped else None,
                      "savepoints": len(rows)})
    total_rows = sum(step["rows"] for step in steps)
    return {"ok": verdict["ok"], "schema_version": verdict["schema_version"],
            "verdict": verdict["verdict"], "steps": steps,
            "entities_with_rows": sum(1 for step in steps if step["rows"]),
            "total_rows": total_rows, "total_savepoints": total_rows,
            "expected_audit_rows": total_rows,
            "problem_count": verdict["problem_count"],
            "partial_predicted": bool(verdict["problem_count"])}


def plan_bundle_file(repo: Repository, path: Path) -> dict[str, Any]:
    """Plan a bundle file against the live store's reference targets."""
    return plan_bundle_data(portability.read_bundle(path),
                            current_schema=repo.store.schema_version(),
                            existing_ids=live_ids(repo))


def bundle_manifest(bundle: dict[str, Any]) -> dict[str, Any]:
    """What a bundle file carries, entity by entity, with its digest.

    Status histograms and id ranges let an operator spot a truncated
    or wrong-season export before validating or importing it; the
    digest is over the canonical encoding, so reformatting the file
    does not change the manifest identity.
    """
    manifest_tables = portability.bundle_tables(bundle)
    entities: dict[str, Any] = {}
    for spec in dependency_order():
        rows = [row for row in (manifest_tables.get(spec.name) or [])
                if isinstance(row, Mapping)]
        statuses: dict[str, int] = {}
        for row in rows:
            label = str(row.get("status"))
            statuses[label] = statuses.get(label, 0) + 1
        ids = sorted(int(row["id"]) for row in rows if type(row.get("id")) is int)
        entities[spec.name] = {
            "rows": len(manifest_tables.get(spec.name) or []),
            "statuses": dict(sorted(statuses.items())),
            "id_range": [ids[0], ids[-1]] if ids else None,
            "fields": [item.name for item in spec.fields]}
    return {"format": bundle.get("format"),
            "exported_at": bundle.get("exported_at"),
            "schema_version": bundle.get("schema_version"),
            "digest": portability.bundle_digest(bundle),
            "entities": entities,
            "rows": sum(entry["rows"] for entry in entities.values()),
            "entities_with_rows": sum(1 for entry in entities.values()
                                      if entry["rows"])}


def manifest_bundle_file(path: Path) -> dict[str, Any]:
    """Manifest of a bundle file plus its on-disk size and mode."""
    manifest = bundle_manifest(portability.read_bundle(path))
    manifest["path"] = str(path)
    manifest["bytes"] = path.stat().st_size
    manifest["mode"] = oct(path.stat().st_mode & 0o777)
    return manifest


def export_page(repo: Repository, *, entity: str, limit: int = 50,
                offset: int = 0, status: str | None = None,
                order_by: str = "id", descending: bool = False
                ) -> dict[str, Any]:
    """One page of an entity's exported rows, filtered and ordered.

    Ordering columns are allowlisted from the spec (never operator
    SQL); limit/offset bind as parameters.  The page carries the
    filtered total and the next offset, so a caller can walk a large
    table without exporting the whole bundle to inspect a slice.
    """
    spec = _entity_or_refuse(entity)
    refuse_input_if(not 1 <= limit <= 1000, "page_limit",
                    f"limit {limit} outside 1..1000")
    refuse_input_if(offset < 0, "page_offset", f"offset {offset} below zero")
    orderable = {"id", "status", "created_at", "updated_at"} | {
        item.name for item in spec.fields}
    refuse_input_if(order_by not in orderable, "page_order",
                    f"cannot order {entity} by {order_by!r}")
    if status is not None:
        refuse_input_if(status not in spec.statuses, "status_unknown",
                        f"{entity} status {status!r} not in {spec.statuses}")
    page_filter = _status_filter(status)
    total = repo.store.scalar_int(
        f'SELECT COUNT(*) FROM "{spec.table}"' + page_filter.where_sql,
        page_filter.bound)
    direction = "DESC" if descending else "ASC"
    page_rows = repo.store.query(
        f'SELECT * FROM "{spec.table}"' + page_filter.where_sql
        + f' ORDER BY "{order_by}" {direction}, id ASC LIMIT ? OFFSET ?',
        (*page_filter.bound, limit, offset))
    next_offset = offset + len(page_rows) if offset + len(page_rows) < total else None
    return {"entity": entity, "rows": page_rows, "returned": len(page_rows),
            "total": total, "limit": limit, "offset": offset,
            "status": status, "order_by": order_by,
            "descending": descending, "next_offset": next_offset,
            "has_more": next_offset is not None}


def _status_filter(status: str | None) -> Any:
    from seasonline.sql_shapes import ClauseBuilder

    builder = ClauseBuilder()
    builder.add_if(status is not None, "status = ?", status)
    return builder


def _entity_or_refuse(name: str) -> Entity:
    from seasonline.errors import InputError
    from seasonline.specs import entity as lookup

    if name not in {spec.name for spec in all_entities()}:
        raise InputError("bundle_unknown_entity", f"unknown entity: {name}")
    return lookup(name)


class _DryRunRollback(Exception):
    """Internal unwind: the dry run proved its point, write nothing."""


def dry_run_bundle(repo: Repository, bundle: dict[str, Any], *, actor: str,
                   at: str) -> dict[str, Any]:
    """Import under one transaction, then roll every row back.

    The real import path runs -- savepoints, reference remapping,
    derived totals, audit rows -- so the verdict is the import's own,
    including its partial classification and retry set; the rollback
    guarantees the store, audit chain included, is byte-identical
    afterwards.  A partial dry run is reported partial, never success.
    """
    dry_run_outcome: dict[str, Any] = {}
    with suppress(_DryRunRollback), repo.store.transaction():
        dry_run_outcome = portability.import_bundle(repo, bundle, actor=actor, at=at)
        raise _DryRunRollback
    dry_run_outcome["dry_run"] = True
    dry_run_outcome["rolled_back"] = True
    return dry_run_outcome


def dry_run_bundle_file(repo: Repository, path: Path, *, actor: str,
                        at: str) -> dict[str, Any]:
    """Dry-run a bundle file against the live store, writing nothing."""
    return dry_run_bundle(repo, portability.read_bundle(path),
                          actor=actor, at=at)


def _rows_by_id(bundle: dict[str, Any], entity: str) -> dict[int, Any]:
    carried = portability.bundle_tables(bundle).get(entity) or []
    return {int(row["id"]): row for row in carried
            if isinstance(row, Mapping) and type(row.get("id")) is int}


def compare_bundles(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Row-level difference between two bundles, entity by entity.

    ``added`` ids exist only on the right, ``removed`` only on the
    left, ``changed`` on both with different row content.  Digests
    name each side exactly; scope blocks ride along so a season
    archive compared with a full export explains itself.
    """
    differences: dict[str, Any] = {}
    for compared_spec in all_entities():
        left_rows = _rows_by_id(left, compared_spec.name)
        right_rows = _rows_by_id(right, compared_spec.name)
        added = sorted(right_rows.keys() - left_rows.keys())
        removed = sorted(left_rows.keys() - right_rows.keys())
        changed = sorted(row_id for row_id in left_rows.keys() & right_rows.keys()
                         if left_rows[row_id] != right_rows[row_id])
        if added or removed or changed:
            differences[compared_spec.name] = {"added": added, "removed": removed,
                                      "changed": changed}
    totals = {kind: sum(len(entry[kind]) for entry in differences.values())
              for kind in ("added", "removed", "changed")}
    return {"left_digest": portability.bundle_digest(left),
            "right_digest": portability.bundle_digest(right),
            "left_scope": left.get("scope"), "right_scope": right.get("scope"),
            "differences": differences, "totals": totals,
            "identical": not differences}


def compare_bundle_files(left: Path, right: Path) -> dict[str, Any]:
    """Compare two bundle files; paths named beside the digests."""
    compared = compare_bundles(portability.read_bundle(left),
                               portability.read_bundle(right))
    return {"left_path": str(left), "right_path": str(right), **compared}


def retry_bundle(bundle: dict[str, Any],
                 retry: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The sub-bundle carrying only a partial import's failed rows.

    Re-importing a whole bundle after a partial import replays landed
    rows into unique constraints; the retry bundle carries exactly the
    failed (entity, index) rows, in dependency order, with the parent
    bundle's format, schema and scope, so the operator fixes those
    rows and imports only them.  A retry entry naming an unknown
    entity or an index the bundle does not carry refuses typed --
    silently dropping it would lose a row the import already failed.
    """
    carried_tables = portability.bundle_tables(bundle)
    wanted: dict[str, list[int]] = {}
    for entry in retry:
        entity_name = entry.get("entity")
        index = entry.get("index")
        refuse_input_if(entity_name not in carried_tables,
                        "retry_entity_unknown",
                        f"retry entity {entity_name!r} not in bundle")
        rows_for_entity = carried_tables[str(entity_name)]
        refuse_input_if(type(index) is not int or not isinstance(rows_for_entity, list)
                        or not 0 <= int(index) < len(rows_for_entity),
                        "retry_index_invalid",
                        f"retry index {index!r} for {entity_name}")
        wanted.setdefault(str(entity_name), []).append(int(index))
    tables: dict[str, list[Any]] = {}
    for spec in dependency_order():
        source_rows = carried_tables.get(spec.name) or []
        tables[spec.name] = [source_rows[i] for i in sorted(wanted.get(spec.name, []))]
    extracted = {"format": bundle.get("format"),
                 "exported_at": bundle.get("exported_at"),
                 "schema_version": bundle.get("schema_version"),
                 "tables": tables}
    if isinstance(bundle.get("scope"), Mapping):
        extracted["scope"] = dict(bundle["scope"])
    extracted["retry_of"] = portability.bundle_digest(bundle)
    extracted["retry_rows"] = sum(len(rows) for rows in tables.values())
    return extracted


def import_readiness(repo: Repository, path: Path, *, actor: str,
                     at: str) -> dict[str, Any]:
    """One readiness verdict for importing a bundle into this store.

    The four judgement legs an operator otherwise runs separately --
    manifest identity, row validation, import plan and rolled-back
    dry run -- composed into a single answer with named blockers.
    ``ready`` is true only when validation is clean and the dry run
    completes; a bundle that validates but collides with live unique
    rows is not ready, and the retry set says which rows collide.
    Nothing writes: the dry run rolls back, the other legs only read.
    """
    manifest = manifest_bundle_file(path)
    validation = validate_bundle_file(repo, path)
    plan = plan_bundle_file(repo, path)
    dry = dry_run_bundle_file(repo, path, actor=actor, at=at)
    blockers: list[str] = []
    if not validation["ok"]:
        blockers.append(f"validation_problems:{validation['problem_count']}")
    if not dry["complete"]:
        blockers.append(f"dry_run_partial:{dry['failed_rows']}")
    return {"path": str(path), "digest": manifest["digest"],
            "ready": not blockers, "blockers": blockers,
            "rows": manifest["rows"],
            "entities_with_rows": manifest["entities_with_rows"],
            "validation_ok": validation["ok"],
            "problem_count": validation["problem_count"],
            "planned_rows": plan["total_rows"],
            "planned_savepoints": plan["total_savepoints"],
            "dry_run_complete": dry["complete"],
            "applied_rows": dry["applied_rows"],
            "failed_rows": dry["failed_rows"],
            "retry": dry["retry"]}
