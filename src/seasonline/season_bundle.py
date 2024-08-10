"""Season-scoped bundles: one season's subtree, import-compatible.

A full export carries every season ever recorded; an archive or a
handover usually wants exactly one.  The scope is a closure over the
spec ref graph, computed from the declarations rather than a
hand-maintained entity list, so a new entity joins the archive by
declaring its refs:

* children join when a ref points at a row already in scope, except
  refs to reference data (league, player, venue, official, sponsor) --
  a player in this season must not drag in their other seasons;
* parents of included rows always join, reference-only, so every ref
  in the bundle resolves inside the bundle on import;
* player-global rows with no season link (medical clearances) and
  unlinked reference rows (sponsors, documents) stay out, named in
  the scope summary rather than silently dropped.

The bundle keeps the ordinary bundle format plus a ``scope`` block;
import, validation, planning and manifest read it unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from seasonline import portability
from seasonline.errors import RefusalError, refuse_input_if
from seasonline.repository import Repository
from seasonline.specs import all_entities

REFERENCE_ENTITIES = frozenset(
    {"league", "player", "venue", "official", "sponsor"})


def _closure(tables: dict[str, list[dict[str, Any]]],
             season_id: int) -> dict[str, set[int]]:
    """Included row ids per entity for ``season_id`` (see module rules)."""
    specs = {spec.name: spec for spec in all_entities()}
    scope: dict[str, set[int]] = {name: set() for name in specs}
    included: dict[str, set[int]] = {name: set() for name in specs}

    def mark(entity: str, row_id: int, *, scoped: bool) -> bool:
        fresh = row_id not in included[entity]
        included[entity].add(row_id)
        if scoped:
            fresh = fresh or row_id not in scope[entity]
            scope[entity].add(row_id)
        return fresh

    mark("season", season_id, scoped=True)
    changed = True
    while changed:
        changed = False
        for name, spec in specs.items():
            for row in tables[name]:
                row_id = int(row["id"])
                child = any(
                    field.kind == "ref"
                    and field.ref not in REFERENCE_ENTITIES
                    and isinstance(row.get(field.name), int)
                    and int(row[field.name]) in scope[field.ref]
                    for field in spec.fields)
                if child and mark(name, row_id, scoped=True):
                    changed = True
                if row_id in included[name]:
                    for field in spec.fields:
                        target = row.get(field.name)
                        if field.kind == "ref" and isinstance(target, int):
                            changed = mark(field.ref, target,
                                           scoped=False) or changed
    return included


def _expected(repo: Repository, season_id: int
              ) -> tuple[dict[str, list[dict[str, Any]]], dict[str, set[int]]]:
    """Live tables plus the season closure, refusing unknown seasons."""
    refuse_input_if(season_id < 1, "season_id_invalid",
                    f"season_id {season_id} below one")
    if repo.find("season", season_id) is None:
        raise RefusalError("season_not_found",
                           f"season {season_id} does not exist")
    live_tables = portability.all_tables(repo)
    return live_tables, _closure(live_tables, season_id)


def _summary(season_id: int, included: dict[str, set[int]]) -> dict[str, Any]:
    counts = {name: len(ids) for name, ids in sorted(included.items())}
    return {"season_id": season_id, "counts": counts,
            "rows": sum(counts.values()),
            "excluded_entities": [name for name, count in counts.items()
                                  if count == 0],
            "reference_entities": sorted(REFERENCE_ENTITIES)}



def season_expected_counts(repo: Repository,
                           season_id: int) -> dict[str, int]:
    """Live closure row counts per entity for one season.

    The counts an archive of this season must carry, entity by
    entity, from the same closure export writes -- so an audit
    comparing a bundle against them judges the archive against
    the season itself, not against the bundle's own claims.
    """
    _live, included = _expected(repo, season_id)
    return {name: len(ids) for name, ids in sorted(included.items())}


def season_scope(repo: Repository, season_id: int) -> dict[str, Any]:
    """Counts and exclusions for one season's archive scope."""
    counts = season_expected_counts(repo, season_id)
    return {"season_id": season_id, "counts": counts,
            "rows": sum(counts.values()),
            "excluded_entities": [name for name, count in counts.items()
                                  if count == 0],
            "reference_entities": sorted(REFERENCE_ENTITIES)}


def season_bundle(repo: Repository, season_id: int, *,
                  exported_at: str) -> dict[str, Any]:
    """The season's rows as an ordinary bundle plus its scope block."""
    live_tables, included = _expected(repo, season_id)
    scoped = {name: [row for row in entity_rows
                     if int(row["id"]) in included[name]]
              for name, entity_rows in sorted(live_tables.items())}
    return {"format": portability.BUNDLE_FORMAT,
            "exported_at": exported_at,
            "schema_version": repo.store.schema_version(),
            "scope": {"kind": "season", **_summary(season_id, included)},
            "tables": scoped}


def write_season_bundle(repo: Repository, season_id: int, path: Path, *,
                        exported_at: str) -> dict[str, Any]:
    """Write the season archive bundle; report scope beside digest."""
    bundle = season_bundle(repo, season_id, exported_at=exported_at)
    written = portability.write_bundle_data(bundle, path)
    return {**written, "season_id": season_id, "scope": bundle["scope"]}


def verify_season_bundle(repo: Repository, season_id: int,
                         path: Path) -> dict[str, Any]:
    """Judge a season verified_bundle against the live season it claims to archive.

    Three independent legs: the scope block names this season, every
    row validates against the specs, and the carried id sets equal
    the live closure exactly -- a missing row is an incomplete
    archive, an extra row is somebody else's season leaking in.
    """
    from seasonline import bundle_views

    verified_bundle = portability.read_bundle(path)
    verified_tables = portability.bundle_tables(verified_bundle)
    scope_block = verified_bundle.get("scope")
    claimed = scope_block.get("season_id") if isinstance(scope_block, dict) else None
    scope_ok = (isinstance(scope_block, dict)
                and scope_block.get("kind") == "season"
                and claimed == season_id)
    _live, expected = _expected(repo, season_id)
    missing: dict[str, list[int]] = {}
    extra: dict[str, list[int]] = {}
    for name, expected_ids in sorted(expected.items()):
        carried = {int(row["id"]) for row in verified_tables.get(name) or []
                   if isinstance(row, dict) and type(row.get("id")) is int}
        if expected_ids - carried:
            missing[name] = sorted(expected_ids - carried)
        if carried - expected_ids:
            extra[name] = sorted(carried - expected_ids)
    verdict = bundle_views.validate_bundle_data(
        verified_bundle, current_schema=repo.store.schema_version(),
        existing_ids=bundle_views.live_ids(repo))
    return {"season_id": season_id, "path": str(path),
            "digest": portability.bundle_digest(verified_bundle),
            "scope_ok": scope_ok, "claimed_season_id": claimed,
            "validation_ok": verdict["ok"],
            "problem_count": verdict["problem_count"],
            "missing": missing, "extra": extra,
            "expected_rows": sum(len(ids) for ids in expected.values()),
            "ok": scope_ok and verdict["ok"] and not missing and not extra}


def archive_summary(path: Path) -> dict[str, Any]:
    """Judge a season archive file on its own, without the live store.

    The scope block is a claim; this view checks the claim against
    the tables actually carried -- per-entity counts equal to the
    scope counts, excluded entities truly empty, the season row
    itself present -- and reports the digest an operator quotes.
    ``verify_season_bundle`` remains the stronger judgement against
    the live season; this one works on a handed-over file alone.
    """
    summary_bundle = portability.read_bundle(path)
    archived_tables = portability.bundle_tables(summary_bundle)
    scope_block = summary_bundle.get("scope")
    claimed_counts: dict[str, Any] = {}
    if isinstance(scope_block, dict) and isinstance(scope_block.get("counts"), dict):
        claimed_counts = scope_block["counts"]
    actual_counts = {name: len(rows) if isinstance(rows, list) else -1
                     for name, rows in sorted(archived_tables.items())}
    count_mismatches = {
        name: {"claimed": claimed_counts.get(name), "actual": actual}
        for name, actual in actual_counts.items()
        if claimed_counts.get(name) != actual}
    season_rows = archived_tables.get("season") or []
    claimed_season = (scope_block.get("season_id")
                      if isinstance(scope_block, dict) else None)
    season_present = any(isinstance(row, dict) and row.get("id") == claimed_season
                         for row in season_rows)
    return {"path": str(path), **portability.bundle_header(summary_bundle),
            "scope_kind": (scope_block.get("kind")
                           if isinstance(scope_block, dict) else None),
            "season_id": claimed_season, "season_present": season_present,
            "counts": actual_counts, "rows": sum(
                count for count in actual_counts.values() if count > 0),
            "count_mismatches": count_mismatches,
            "excluded_entities": [name for name, count in actual_counts.items()
                                  if count == 0],
            "consistent": (isinstance(scope_block, dict)
                           and scope_block.get("kind") == "season"
                           and season_present and not count_mismatches)}


def archive_readiness(repo: Repository, season_id: int,
                      path: Path) -> dict[str, Any]:
    """One readiness verdict for a season archive against the live season.

    Composes the file-only summary (scope claim versus carried
    tables) with the live verification (scope, validation and exact
    id closure) into named archive_blockers, so a handover check is one
    answer instead of two reports reconciled by eye.  Ready means
    the archive is internally consistent and complete for this
    season; anything else names the failing leg.
    """
    archive_claim = archive_summary(path)
    live_verification = verify_season_bundle(repo, season_id, path)
    archive_blockers: list[str] = []
    if not archive_claim["consistent"]:
        archive_blockers.append("archive_inconsistent")
    if not live_verification["scope_ok"]:
        archive_blockers.append("scope_mismatch")
    if not live_verification["validation_ok"]:
        archive_blockers.append(f"validation_problems:{live_verification['problem_count']}")
    if live_verification["missing"]:
        archive_blockers.append("missing_rows:" + ",".join(sorted(live_verification["missing"])))
    if live_verification["extra"]:
        archive_blockers.append("extra_rows:" + ",".join(sorted(live_verification["extra"])))
    return {"season_id": season_id, "path": str(path),
            "digest": archive_claim["digest"], "ready": not archive_blockers,
            "blockers": archive_blockers, "rows": archive_claim["rows"],
            "expected_rows": live_verification["expected_rows"],
            "consistent": archive_claim["consistent"],
            "scope_ok": live_verification["scope_ok"],
            "validation_ok": live_verification["validation_ok"],
            "missing": live_verification["missing"],
            "extra": live_verification["extra"],
            "count_mismatches": archive_claim["count_mismatches"],
            "excluded_entities": archive_claim["excluded_entities"]}
