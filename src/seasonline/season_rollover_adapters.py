"""Live adapters for rollover, record book and next-season seeding.

Counts are season-scoped where the entity reaches a season and
global for carry entities (venues and officials belong to the
league, not one season).  The record book reads archived seasons
only; appearances are distinct fixtures with a recorded event
for the player, named as such rather than dressed as sheet
namings the aggregate did not read.  Nothing here writes.
"""

from __future__ import annotations

from pathlib import Path

from seasonline import portability, season_bundle
from seasonline.domain_standings import standings, table_cell
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.season_records import PlayerSeasonLine, record_book
from seasonline.season_rollover import (
    ArchiveAudit,
    FinalTableLine,
    RolloverCount,
    archive_completeness,
    next_season_seeding,
    rollover_plan,
)
from seasonline.sql_shapes import (
    EVENT_FIXTURE_JOIN,
    EVENT_PLAYER_JOIN,
    EVENT_TEAM_JOIN,
    FIXTURE_DIVISION_JOIN,
    TEAM_DIVISION_JOIN,
)
from seasonline.timeutil import parse_date

RolloverBoard = dict[str, object]

# (entity, count SQL, open SQL or None); ? binds the season id.
_COUNT_QUERIES: tuple[tuple[str, str, str | None], ...] = (
    ("venue", "SELECT COUNT(*) FROM venues", None),
    ("official", "SELECT COUNT(*) FROM officials", None),
    ("player", "SELECT COUNT(*) FROM players", None),
    ("division", "SELECT COUNT(*) FROM divisions WHERE season_id = ?", None),
    ("team", "SELECT COUNT(*) FROM teams t" + TEAM_DIVISION_JOIN
     + " WHERE d.season_id = ?", None),
    ("registration", "SELECT COUNT(*) FROM registrations"
     " WHERE season_id = ?", None),
    ("fixture", "SELECT COUNT(*) FROM fixtures f" + FIXTURE_DIVISION_JOIN
     + " WHERE d.season_id = ?",
     "SELECT COUNT(*) FROM fixtures f" + FIXTURE_DIVISION_JOIN
     + " WHERE d.season_id = ?"
     " AND f.status IN ('scheduled', 'confirmed', 'postponed')"),
    ("result", "SELECT COUNT(*) FROM results r JOIN fixtures f"
     " ON f.id = r.fixture_id" + FIXTURE_DIVISION_JOIN
     + " WHERE d.season_id = ?", None),
    ("discipline-case", "SELECT COUNT(*) FROM discipline_cases",
     "SELECT COUNT(*) FROM discipline_cases"
     " WHERE status IN ('reported', 'charged', 'hearing', 'appealed')"),
    ("invoice", "SELECT COUNT(*) FROM invoices WHERE season_id = ?",
     "SELECT COUNT(*) FROM invoices WHERE season_id = ?"
     " AND balance_cents > 0 AND status != 'void'"),
    ("incident", "SELECT COUNT(*) FROM incidents",
     "SELECT COUNT(*) FROM incidents"
     " WHERE status IN ('reported', 'investigating')"),
    ("award", "SELECT COUNT(*) FROM awards WHERE season_id = ?", None),
)


def _season_counts(repo: Repository,
                   season_id: int) -> list[RolloverCount]:
    """Stored counts per rollover entity, open rows beside them.

    Season-scoped where the entity reaches a season, global for
    carry entities; one scalar query per declared row, never a
    query per stored row.
    """
    counts: list[RolloverCount] = []
    for entity_name, count_sql, open_sql in _COUNT_QUERIES:
        bind = (season_id,) if "?" in count_sql else ()
        if open_sql and "?" in open_sql:
            open_rows = repo.store.scalar_int(open_sql, (season_id,))
        elif open_sql:
            open_rows = repo.store.scalar_int(open_sql, ())
        else:
            open_rows = 0
        counts.append(RolloverCount(
            entity_name, repo.store.scalar_int(count_sql, bind), open_rows))
    return counts



def _archive_counts(path: Path) -> tuple[dict[str, object], dict[str, int]]:
    """A bundle with its carried row counts per entity."""
    bundle = portability.read_bundle(path)
    tables = portability.bundle_tables(bundle)
    archived = {name: len(rows) if isinstance(rows, list) else 0
                for name, rows in tables.items()}
    return bundle, archived


def _audit_lines(audit: ArchiveAudit) -> list[dict[str, object]]:
    """Archive audit entity lines as output rows."""
    return [{"entity": line.audit_entity,
             "expected": line.audit_expected,
             "archived": line.audit_archived,
             "missing": line.audit_missing,
             "extra": line.audit_extra,
             "status": line.audit_status}
            for line in audit.audit_lines]


def season_archive_audit(repo: Repository, season_id: int,
                         path: Path) -> RolloverBoard:
    """Archive completeness: bundle counts against the live season.

    Expected counts are the season closure export would write;
    archived counts are the rows the bundle actually carries.
    Missing rows are history lost, extra rows another season
    leaking in; both fail, with completeness in basis points
    and every problem entity named.  The scope claim rides
    along so a bundle for another season is obvious even when
    its counts happen to match.
    """
    expected = season_bundle.season_expected_counts(repo, season_id)
    return _archive_verdict(expected, season_id, path)


def _archive_verdict(expected: dict[str, int], season_id: int,
                     path: Path) -> RolloverBoard:
    """Completeness verdict for one archive_bundle against expected counts."""
    archive_bundle, archived_counts = _archive_counts(path)
    judged_entities = sorted(name for name in set(expected) | set(archived_counts)
                    if expected.get(name, 0) or archived_counts.get(name, 0))
    archive_audit = archive_completeness(
        [RolloverCount(name, expected.get(name, 0)) for name in judged_entities],
        [RolloverCount(name, archived_counts.get(name, 0)) for name in judged_entities])
    archive_scope = archive_bundle.get("scope")
    claimed_season = archive_scope.get("season_id") if isinstance(archive_scope, dict) else None
    return {"season_id": season_id, "path": str(path),
            "digest": portability.bundle_digest(archive_bundle),
            "claimed_season_id": claimed_season,
            "scope_matches": claimed_season == season_id,
            "complete": archive_audit.audit_complete and claimed_season == season_id,
            "completeness_basis_points": archive_audit.audit_completeness_bp,
            "expected_rows": archive_audit.audit_expected_rows,
            "archived_rows": archive_audit.audit_archived_rows,
            "problem_entities": list(archive_audit.audit_problem_entities),
            "entities": _audit_lines(archive_audit)}


def season_archive_compare(repo: Repository, season_id: int, *,
                           left: str, right: str) -> RolloverBoard:
    """Two archives of one season judged against the live closure.

    Each bundle earns its own completeness verdict; the board
    then names the closer_archive archive and every entity whose
    carried count differs between them, so choosing which
    handover file to trust is evidence, not file timestamps.
    Identical digests report as the same archive twice.
    """
    compare_expected = season_bundle.season_expected_counts(repo, season_id)
    left_archive = _archive_verdict(compare_expected, season_id, Path(left))
    right_archive = _archive_verdict(compare_expected, season_id, Path(right))
    _left_bundle, left_carried = _archive_counts(Path(left))
    _right_bundle, right_carried = _archive_counts(Path(right))
    entity_deltas = [{"entity": name,
               "expected": compare_expected.get(name, 0),
               "left": left_carried.get(name, 0),
               "right": right_carried.get(name, 0),
               "delta": right_carried.get(name, 0)
               - left_carried.get(name, 0)}
              for name in sorted(set(left_carried) | set(right_carried))
              if left_carried.get(name, 0) != right_carried.get(name, 0)]
    left_completeness = int(str(left_archive["completeness_basis_points"]))
    right_completeness = int(str(right_archive["completeness_basis_points"]))
    closer_archive = ("identical" if left_archive["digest"]
              == right_archive["digest"]
              else "left" if left_completeness > right_completeness
              else "right" if right_completeness > left_completeness else "tied")
    return {"season_id": season_id, "left": left, "right": right,
            "closer": closer_archive,
            "completeness_delta_basis_points": right_completeness - left_completeness,
            "left_complete": left_archive["complete"],
            "right_complete": right_archive["complete"],
            "left_completeness_basis_points": left_completeness,
            "right_completeness_basis_points": right_completeness,
            "left_problem_entities": left_archive["problem_entities"],
            "right_problem_entities": right_archive["problem_entities"],
            "entity_deltas": entity_deltas}


def season_rollover(repo: Repository, season_id: int, *,
                    as_of: str) -> RolloverBoard:
    """Rollover plan for one season from stored entity counts."""
    rollover_season = repo.get("season", season_id)
    reading_day = parse_date(as_of, field="as_of")
    counts = _season_counts(repo, season_id)
    plan = rollover_plan(
        counts, as_of=reading_day,
        season_ends_on=parse_date(str(rollover_season["ends_on"]),
                                  field="ends_on"))
    return {"season_id": season_id, "season": rollover_season["name"],
            "as_of": as_of, "ready": plan.plan_ready,
            "blockers": list(plan.plan_blockers),
            "carry_rows": plan.plan_carry_rows,
            "reset_rows": plan.plan_reset_rows,
            "archive_rows": plan.plan_archive_rows,
            "entities": [{"entity": line.line_entity,
                          "disposition": line.line_disposition,
                          "rows": line.line_rows,
                          "open_rows": line.line_open_rows,
                          "share_basis_points": line.line_share_bp}
                         for line in plan.plan_lines]}


def league_record_book(repo: Repository, league_id: int, *,
                       as_of: str, limit: int = 10) -> RolloverBoard:
    """All-time scorers across the league's archived seasons."""
    record_league = repo.get("league", league_id)
    parse_date(as_of, field="as_of")
    season_rows = repo.store.query(
        "SELECT id, name FROM seasons WHERE league_id = ?"
        " AND status = 'archived' ORDER BY starts_on, id", (league_id,))
    if not season_rows:
        raise RefusalError("record_book_no_archived_seasons",
                           "league has no archived seasons to read")
    season_order = {int(row["id"]): index + 1
                    for index, row in enumerate(season_rows)}
    season_label = {int(row["id"]): str(row["name"]) for row in season_rows}
    placeholders = ", ".join("?" for _ in season_rows)
    event_rows = repo.store.query(
        "SELECT p.full_name, d.season_id, t.name AS team_name,"
        " SUM(e.event_type IN ('goal', 'penalty')) AS goals,"
        " COUNT(DISTINCT e.fixture_id) AS appearances"
        " FROM match_events e" + EVENT_PLAYER_JOIN + EVENT_TEAM_JOIN
        + EVENT_FIXTURE_JOIN + FIXTURE_DIVISION_JOIN
        + f" WHERE d.season_id IN ({placeholders}) AND e.status != 'void'"
        " GROUP BY p.full_name, d.season_id, t.name",
        tuple(season_order))
    if not event_rows:
        raise RefusalError("record_book_no_events",
                           "archived seasons hold no player events")
    # One line per player-season: merge team splits inside a season.
    merged: dict[tuple[str, int], tuple[str, int, int]] = {}
    for row in event_rows:
        key = (str(row["full_name"]), int(row["season_id"]))
        team_name, goals, appearances = merged.get(
            key, (str(row["team_name"]), 0, 0))
        merged[key] = (team_name, goals + int(row["goals"] or 0),
                       appearances + int(row["appearances"] or 0))
    book = record_book([PlayerSeasonLine(
        line_player=name, line_season_order=season_order[season_id],
        line_season_label=season_label[season_id],
        line_team=entry[0], line_goals=entry[1],
        line_appearances=entry[2])
        for (name, season_id), entry in merged.items()], limit=limit)
    return {"league_id": league_id, "league": record_league["name"],
            "as_of": as_of, "archived_seasons": len(season_rows),
            "records": [{"player": line.record_player,
                         "seasons": line.record_seasons,
                         "goals": line.record_goals,
                         "event_appearances": line.record_appearances,
                         "goals_per_appearance_basis_points":
                             line.record_goals_per_appearance_bp,
                         "best_season": line.record_best_season_label,
                         "best_season_goals": line.record_best_season_goals,
                         "scoring_streak": line.record_scoring_streak,
                         "teams": list(line.record_teams)}
                        for line in book]}


def season_seeding(repo: Repository, season_id: int, *, as_of: str,
                   promotion_places: int = 2,
                   relegation_places: int = 2) -> RolloverBoard:
    """Next-season tier seeds from this season's live tables."""
    seeding_season = repo.get("season", season_id)
    division_rows = repo.store.query(
        "SELECT id, name, tier FROM divisions WHERE season_id = ?"
        " AND status != 'archived' ORDER BY tier, name", (season_id,))
    if not division_rows:
        raise RefusalError("seeding_no_divisions",
                           "season has no divisions to seed from")
    finals: list[FinalTableLine] = []
    for division in division_rows:
        for row in standings(repo, int(division["id"]), as_of=as_of):
            finals.append(FinalTableLine(
                final_team=str(row["team"]),
                final_division=str(division["name"]),
                final_tier=int(division["tier"]),
                final_position=table_cell(row, "position"),
                final_points=table_cell(row, "points")))
    seeds = next_season_seeding(
        finals, promotion_places=promotion_places,
        relegation_places=relegation_places,
        tier_count=max(int(row["tier"]) for row in division_rows))
    return {"season_id": season_id, "season": seeding_season["name"],
            "as_of": as_of,
            "seeds": [{"team": line.seed_team,
                       "from_division": line.seed_from_division,
                       "to_tier": line.seed_to_tier,
                       "seed": line.seed_number,
                       "movement": line.seed_movement}
                      for line in seeds]}


def season_handover_readiness(repo: Repository, season_id: int, *,
                              as_of: str,
                              path: str | None = None) -> RolloverBoard:
    """One handover verdict: handover_rollover, handover_archive and handover_seeding legs.

    Rollover handover_blockers, handover_archive completeness (when a bundle
    path is declared) and next-season handover_seeding compose into a
    single ready flag with every blocker named in leg order,
    so closing a season is one answer instead of three boards
    reconciled by eye.  Without a path the handover_archive leg is
    named as not judged, never silently passed.
    """
    handover_rollover = season_rollover(repo, season_id, as_of=as_of)
    handover_rollover_blockers = handover_rollover["blockers"]
    handover_blockers = [f"rollover:{blocker}" for blocker in
                (handover_rollover_blockers
                 if isinstance(handover_rollover_blockers, list) else [])]
    handover_archive: RolloverBoard | None = None
    if path is not None:
        handover_archive = season_archive_audit(repo, season_id, Path(path))
        if not handover_archive["complete"]:
            handover_problems = handover_archive["problem_entities"]
            handover_blockers.append(
                "archive_incomplete:" + ",".join(
                    handover_problems if isinstance(handover_problems, list) else []))
    try:
        handover_seeding = season_seeding(repo, season_id, as_of=as_of)
        handover_seed_rows = handover_seeding["seeds"]
        handover_seeds = len(handover_seed_rows) if isinstance(handover_seed_rows, list) else 0
    except RefusalError as refusal:
        handover_seeds = 0
        handover_blockers.append(f"seeding:{refusal.code}")
    return {"season_id": season_id, "season": handover_rollover["season"],
            "as_of": as_of, "ready": not handover_blockers,
            "blockers": handover_blockers,
            "rollover_ready": handover_rollover["ready"],
            "carry_rows": handover_rollover["carry_rows"],
            "reset_rows": handover_rollover["reset_rows"],
            "archive_rows": handover_rollover["archive_rows"],
            "archive_judged": handover_archive is not None,
            "archive_complete": (handover_archive["complete"]
                                 if handover_archive else None),
            "archive_completeness_basis_points": (
                handover_archive["completeness_basis_points"] if handover_archive else None),
            "seeds": handover_seeds}
