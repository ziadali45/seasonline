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

def season_scope(repo: Repository, season_id: int) -> dict[str, Any]:
    """Counts and exclusions for one season's archive scope."""
    refuse_input_if(season_id < 1, "season_id_invalid",
                    f"season_id {season_id} below one")
    if repo.find("season", season_id) is None:
        raise RefusalError("season_not_found",
                           f"season {season_id} does not exist")
    tables = portability.all_tables(repo)
    included = _closure(tables, season_id)
    counts = {name: len(ids) for name, ids in sorted(included.items())}
    return {"season_id": season_id, "counts": counts,
            "rows": sum(counts.values()),
            "excluded_entities": [name for name, count in counts.items()
                                  if count == 0],
            "reference_entities": sorted(REFERENCE_ENTITIES)}


def season_bundle(repo: Repository, season_id: int, *,
                  exported_at: str) -> dict[str, Any]:
    """The season's rows as an ordinary bundle plus its scope block."""
    summary = season_scope(repo, season_id)
    tables = portability.all_tables(repo)
    included = _closure(tables, season_id)
    scoped = {name: [row for row in rows if int(row["id"]) in included[name]]
              for name, rows in sorted(tables.items())}
    return {"format": portability.BUNDLE_FORMAT,
            "exported_at": exported_at,
            "schema_version": repo.store.schema_version(),
            "scope": {"kind": "season", **summary},
            "tables": scoped}



def write_season_bundle(repo: Repository, season_id: int, path: Path, *,
                        exported_at: str) -> dict[str, Any]:
    """Write the season archive bundle; report scope beside digest."""
    bundle = season_bundle(repo, season_id, exported_at=exported_at)
    written = portability.write_bundle_data(bundle, path)
    return {**written, "season_id": season_id, "scope": bundle["scope"]}
