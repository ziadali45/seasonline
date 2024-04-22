"""Bundle comparison, retry extraction and import readiness.

Split from ``bundle_views``: validation, planning, manifest and
paging stay there, while the row-level difference between two
bundles, the sub-bundle carrying only a partial import's failed
rows, and the composed readiness verdict live here.  ``bundle_views``
re-exports these names so existing callers keep one import home.
Nothing here writes except the rolled-back dry run readiness
composes; a bundle is judged before any savepoint opens.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from seasonline import portability
from seasonline.errors import InputError, refuse_input_if
from seasonline.repository import Repository
from seasonline.specs import all_entities, dependency_order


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
    retry_tables = portability.bundle_tables(bundle)
    wanted: dict[str, list[int]] = {}
    for entry in retry:
        entity_name = entry.get("entity")
        index = entry.get("index")
        refuse_input_if(entity_name not in retry_tables,
                        "retry_entity_unknown",
                        f"retry entity {entity_name!r} not in bundle")
        rows_for_entity = retry_tables[str(entity_name)]
        if (not isinstance(index, int) or isinstance(index, bool)
                or not isinstance(rows_for_entity, list)
                or not 0 <= index < len(rows_for_entity)):
            raise InputError("retry_index_invalid",
                             f"retry index {index!r} for {entity_name}")
        wanted.setdefault(str(entity_name), []).append(index)
    tables: dict[str, list[Any]] = {}
    for retry_spec in dependency_order():
        source_rows = retry_tables.get(retry_spec.name) or []
        tables[retry_spec.name] = [source_rows[i] for i in sorted(wanted.get(retry_spec.name, []))]
    header = portability.bundle_header(bundle)
    extracted = {"format": header["format"],
                 "exported_at": header["exported_at"],
                 "schema_version": header["schema_version"],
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
    dry run -- composed into a single answer with named import_blockers.
    ``ready`` is true only when validation is clean and the dry run
    completes; a bundle that validates but collides with live unique
    rows is not ready, and the retry set says which rows collide.
    Nothing writes: the dry run rolls back, the other legs only read.
    """
    from seasonline import bundle_views  # deferred: bundle_views re-exports this module

    readiness_manifest = bundle_views.manifest_bundle_file(path)
    validation = bundle_views.validate_bundle_file(repo, path)
    plan = bundle_views.plan_bundle_file(repo, path)
    dry = bundle_views.dry_run_bundle_file(repo, path, actor=actor, at=at)
    import_blockers: list[str] = []
    if not validation["ok"]:
        import_blockers.append(f"validation_problems:{validation['problem_count']}")
    if not dry["complete"]:
        import_blockers.append(f"dry_run_partial:{dry['failed_rows']}")
    return {"path": str(path), "digest": readiness_manifest["digest"],
            "ready": not import_blockers, "blockers": import_blockers,
            "rows": readiness_manifest["rows"],
            "entities_with_rows": readiness_manifest["entities_with_rows"],
            "validation_ok": validation["ok"],
            "problem_count": validation["problem_count"],
            "planned_rows": plan["total_rows"],
            "planned_savepoints": plan["total_savepoints"],
            "dry_run_complete": dry["complete"],
            "applied_rows": dry["applied_rows"],
            "failed_rows": dry["failed_rows"],
            "retry": dry["retry"]}
