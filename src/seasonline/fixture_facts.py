"""One season fixture read for gate, media and calendar boards.

Harmonisation, ticketing and broadcast all walk the same
stored rows -- fixture, division, both clubs, venue and the
live result's attendance -- so the query and the club keying
(``club_name`` falling back to team name) live here once.
Points are earned points from verified/recorded results at
the season's own win/draw values, computed set-based.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.broadcast import MediaFixture
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_TEAMS_JOIN, FIXTURES_WITH_DIVISION, SEASON_WHERE
from seasonline.store import Row
from seasonline.ticketing import GateFixture
from seasonline.timeutil import minutes_of, parse_date, parse_time

_LIVE = "('scheduled','confirmed','postponed','played','forfeited')"
# Earned-points joins shared by the home and away halves of the
# team-points union: season scoring values and the live result.
_POINTS_JOINS = (" JOIN seasons s ON s.id = d.season_id"
                 " JOIN results r ON r.fixture_id = f.id AND r.status != 'void'")


def season_fixture_rows(repo: Repository, season_id: int, *,
                        from_day: str | None = None) -> list[Row]:
    """Season fixtures with division, clubs, venue, attendance."""
    repo.get("season", season_id)
    fact_sql = ("SELECT f.id AS fixture_id, f.scheduled_on, f.kickoff_at, f.status,"
        " f.originally_on, f.round_number, f.home_team_id, f.away_team_id,"
        " d.name AS competition, d.tier, d.match_minutes,"
        " h.name AS home_name, h.club_name AS home_club,"
        " a.name AS away_name, a.club_name AS away_club,"
        " v.name AS venue, v.capacity AS venue_capacity,"
        " v.floodlights AS venue_floodlights, v.status AS venue_status,"
        " r.attendance AS attendance" + FIXTURES_WITH_DIVISION + FIXTURE_TEAMS_JOIN
        + " LEFT JOIN venues v ON v.id = f.venue_id"
        " LEFT JOIN results r ON r.fixture_id = f.id AND r.status != 'void'"
        f" WHERE d.season_id = ? AND f.status IN {_LIVE}")
    fact_params: tuple[object, ...] = (season_id,)
    if from_day is not None:
        fact_sql += " AND f.scheduled_on >= ?"
        fact_params = (season_id, parse_date(from_day, field="as_of").isoformat())
    return repo.store.query(fact_sql + " ORDER BY f.scheduled_on, f.kickoff_at, f.id",
                            fact_params)


def _optional_int(row: Row, key: str) -> int | None:
    """Stored optional integer column, None when the row lacks it.

    Attendance and venue capacity are both nullable readings;
    spelling the conversion once keeps a stored zero distinct
    from a missing reading on gate and media boards alike.
    """
    return int(row[key]) if row[key] is not None else None


def require_fixture_rows(rows: list[Row], code: str, season_id: int,
                         as_of: str) -> list[Row]:
    """Refuse an empty season rather than reporting it clear."""
    if not rows:
        raise RefusalError(code, f"season {season_id} has no fixtures from {as_of}")
    return rows


def gate_fixtures(rows: list[Row]) -> tuple[GateFixture, ...]:
    """Stored rows as gate facts, attendance/capacity as stored."""
    return tuple(GateFixture(gate_fixture_id=int(row["fixture_id"]),
        gate_division=str(row["competition"]), gate_tier=int(row["tier"]),
        gate_home=str(row["home_club"] or row["home_name"]),
        gate_away=str(row["away_club"] or row["away_name"]),
        gate_on=parse_date(str(row["scheduled_on"]), field="scheduled_on"),
        gate_status=str(row["status"]),
        gate_attendance=_optional_int(row, "attendance"),
        gate_capacity=_optional_int(row, "venue_capacity"),
        gate_venue=str(row["venue"]) if row["venue"] else None) for row in rows)


def team_points(repo: Repository, season_id: int) -> dict[int, int]:
    """Earned points per team from live results, set-based."""
    point_rows = repo.store.query(
        "SELECT team_id, SUM(points) AS points FROM ("
        " SELECT f.home_team_id AS team_id,"
        " CASE WHEN r.home_score > r.away_score THEN s.points_win"
        " WHEN r.home_score = r.away_score THEN s.points_draw" " ELSE s.points_loss END AS points"
        + FIXTURES_WITH_DIVISION
        + _POINTS_JOINS
        + SEASON_WHERE +
        " UNION ALL SELECT f.away_team_id,"
        " CASE WHEN r.away_score > r.home_score THEN s.points_win"
        " WHEN r.away_score = r.home_score THEN s.points_draw"
        " ELSE s.points_loss END" + FIXTURES_WITH_DIVISION
        + _POINTS_JOINS
        + " WHERE d.season_id = ?) GROUP BY team_id", (season_id, season_id))
    return {int(row["team_id"]): int(row["points"] or 0) for row in point_rows}


def media_fixtures(rows: list[Row],
                   points: dict[int, int]) -> tuple[MediaFixture, ...]:
    """Stored rows as media facts with earned-points stakes."""
    return tuple(MediaFixture(media_fixture_id=int(row["fixture_id"]),
        media_division=str(row["competition"]), media_tier=int(row["tier"]),
        media_home=str(row["home_club"] or row["home_name"]),
        media_away=str(row["away_club"] or row["away_name"]),
        media_on=parse_date(str(row["scheduled_on"]), field="scheduled_on"),
        media_kickoff_minutes=minutes_of(parse_time(str(row["kickoff_at"]),
                                                    field="kickoff_at")),
        media_match_minutes=int(row["match_minutes"]),
        media_status=str(row["status"]), media_round=int(row["round_number"]),
        media_venue=str(row["venue"]) if row["venue"] else None,
        media_capacity=_optional_int(row, "venue_capacity"),
        media_floodlights=bool(row["venue_floodlights"]),
        media_venue_status=(str(row["venue_status"])
                            if row["venue_status"] else None),
        media_originally_on=(parse_date(str(row["originally_on"]),
                                        field="originally_on")
                             if row["originally_on"] else None),
        media_home_points=points.get(int(row["home_team_id"]), 0),
        media_away_points=points.get(int(row["away_team_id"]), 0)) for row in rows)
