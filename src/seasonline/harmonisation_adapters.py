"""Live harmonisation boards over a season's combined calendar.

The pure engines judge dated fixtures; this module reads every
division of a season into those fixtures -- clubs keyed by
``club_name`` falling back to team name, exactly as the
congestion boards key them, venues by name, and officials from
confirmed or completed appointments.  Nothing here writes.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.harmonisation import DatedFixture, clash_lines
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    ASSIGNMENT_FIXTURE_JOIN,
    FIXTURE_DIVISION_JOIN,
    FIXTURE_TEAMS_JOIN,
    FIXTURES_WITH_DIVISION,
)
from seasonline.timeutil import parse_date


def _dated_fixtures(repo: Repository, season_id: int, *,
                    from_day: str | None = None) -> list[DatedFixture]:
    """Season fixtures as dated fixtures, optionally from a day.

    Cancelled and abandoned fixtures leave the calendar;
    postponed fixtures stay, on their rescheduled date, because
    that is the date the other competitions must harmonise with.
    """
    dated_season = repo.get("season", season_id)
    _ = dated_season["id"]
    dated_sql = ("SELECT f.id AS fixture_id, f.scheduled_on, f.status, f.originally_on,"
        " d.name AS competition, h.name AS home_name, h.club_name AS home_club,"
        " a.name AS away_name, a.club_name AS away_club, v.name AS venue"
        + FIXTURES_WITH_DIVISION + FIXTURE_TEAMS_JOIN  # dated calendar
        + " LEFT JOIN venues v ON v.id = f.venue_id"
        " WHERE d.season_id = ? AND f.status IN ('scheduled','confirmed','postponed',"
        " 'played','forfeited')")
    dated_params: tuple[object, ...] = (season_id,)
    if from_day is not None:
        dated_sql += " AND f.scheduled_on >= ?"
        dated_params = (season_id, parse_date(from_day, field="as_of").isoformat())
    dated_rows = repo.store.query(dated_sql + " ORDER BY f.scheduled_on, f.id", dated_params)
    dated_officials: dict[int, list[str]] = {}
    for official_row in repo.store.query(
            "SELECT a.fixture_id, o.full_name FROM official_assignments a"
            " JOIN officials o ON o.id = a.official_id"
            + ASSIGNMENT_FIXTURE_JOIN + FIXTURE_DIVISION_JOIN +
            " WHERE d.season_id = ? AND a.status IN ('confirmed','completed')"
            " ORDER BY a.fixture_id, o.full_name", (season_id,)):
        dated_officials.setdefault(int(official_row["fixture_id"]),
                                   []).append(str(official_row["full_name"]))
    return [DatedFixture(harm_fixture_id=int(row["fixture_id"]),
        harm_competition=str(row["competition"]),
        harm_on=parse_date(str(row["scheduled_on"]), field="scheduled_on"),
        harm_home_club=str(row["home_club"] or row["home_name"]),
        harm_away_club=str(row["away_club"] or row["away_name"]),
        harm_venue=str(row["venue"]) if row["venue"] else None,
        harm_officials=tuple(dated_officials.get(int(row["fixture_id"]), ())),
        harm_status=str(row["status"])) for row in dated_rows]


def _require_fixtures(fixtures: list[DatedFixture], code: str, season_id: int,
                      as_of: str) -> list[DatedFixture]:
    """Refuse an empty calendar rather than reporting it clear."""
    if not fixtures:
        raise RefusalError(code, f"season {season_id} has no fixtures from {as_of}")
    return fixtures


def season_calendar_clashes(repo: Repository, season_id: int, *, as_of: str) -> dict[str, object]:
    """Cross-competition same-day clashes from ``as_of``."""
    clash_fixtures = _require_fixtures(_dated_fixtures(repo, season_id, from_day=as_of),
                                       "calendar_clashes_no_fixtures", season_id, as_of)
    clash_found = clash_lines(clash_fixtures)
    return {"season_id": season_id, "as_of": as_of, "fixtures": len(clash_fixtures),
            "clashes": len(clash_found),
            "club_clashes": sum(1 for row in clash_found if row.clash_kind == "club"),
            "venue_clashes": sum(1 for row in clash_found if row.clash_kind == "venue"),
            "official_clashes": sum(1 for row in clash_found if row.clash_kind == "official"),
            "lines": [{"kind": row.clash_kind, "resource": row.clash_resource,
                       "on": row.clash_on.isoformat(),
                       "competitions": list(row.clash_competitions),
                       "fixture_ids": list(row.clash_fixture_ids),
                       "verdict": row.clash_verdict} for row in clash_found]}
