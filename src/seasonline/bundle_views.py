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

from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any

from seasonline import portability
from seasonline.errors import InputError, refuse_input_if
from seasonline.repository import Repository
from seasonline.specs import Entity, all_entities, dependency_order


def bundle_manifest(bundle: dict[str, Any]) -> dict[str, Any]:
    """What a bundle file carries, entity by entity, with its digest.

    Status histograms and id ranges let an operator spot a truncated
    or wrong-season export before validating or importing it; the
    digest is over the canonical encoding, so reformatting the file
    does not change the manifest identity.
    """
    manifest_tables = portability.bundle_tables(bundle)
    entities: dict[str, Any] = {}
    for manifest_spec in dependency_order():
        rows = [row for row in (manifest_tables.get(manifest_spec.name) or [])
                if isinstance(row, Mapping)]
        statuses: dict[str, int] = {}
        for row in rows:
            label = str(row.get("status"))
            statuses[label] = statuses.get(label, 0) + 1
        ids = sorted(int(row["id"]) for row in rows if type(row.get("id")) is int)
        entities[manifest_spec.name] = {
            "rows": len(manifest_tables.get(manifest_spec.name) or []),
            "statuses": dict(sorted(statuses.items())),
            "id_range": [ids[0], ids[-1]] if ids else None,
            "fields": [item.name for item in manifest_spec.fields]}
    return {**portability.bundle_header(bundle),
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
                order_by: str = "id", descending: bool = False) -> dict[str, Any]:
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
    return dry_run_bundle(repo, portability.read_bundle(path), actor=actor, at=at)

# Comparison/retry/readiness live in bundle_compare; re-exported here
# so callers keep the one bundle_views import home they already use.
from seasonline.bundle_compare import (  # noqa: E402
    compare_bundle_files,
    compare_bundles,
    import_readiness,
    retry_bundle,
)
from seasonline.bundle_validation import (  # noqa: E402
    live_ids,
    plan_bundle_data,
    plan_bundle_file,
    validate_bundle_data,
    validate_bundle_file,
)

__all__ = ["compare_bundle_files", "compare_bundles", "import_readiness",
           "live_ids", "plan_bundle_data", "plan_bundle_file",
           "retry_bundle", "validate_bundle_data", "validate_bundle_file"]
