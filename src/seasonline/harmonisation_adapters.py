"""Live harmonisation boards over a season's combined calendar.

The pure engines judge dated fixtures; this module reads every
division of a season into those fixtures -- clubs keyed by
``club_name`` falling back to team name, exactly as the
congestion boards key them, venues by name, and officials from
confirmed or completed appointments.  Nothing here writes.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.harmonisation import (
    DatedFixture,
    ProtectedWindow,
    clash_lines,
    density_lines,
    protected_verdict,
)
from seasonline.harmonisation_dates import displacement_lines, free_date_lines, phase_lines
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


def season_protected_dates(repo: Repository, season_id: int, *, as_of: str,
                           protected_starts_on: str, protected_ends_on: str,
                           protected_label: str = "protected window", buffer_days: int = 0,
                           exempt_competition: str = "") -> dict[str, object]:
    """Fixtures intruding on a protected window from ``as_of``."""
    protected_fixtures = _require_fixtures(
        _dated_fixtures(repo, season_id, from_day=as_of),
        "protected_dates_no_fixtures", season_id, as_of)
    protected_window = ProtectedWindow(protected_label,
        parse_date(protected_starts_on, field="protected_starts_on"),
        parse_date(protected_ends_on, field="protected_ends_on"))
    protected_result = protected_verdict(protected_fixtures, protected_window,
        buffer_days=buffer_days,
        exempt_competitions=(exempt_competition,) if exempt_competition else ())
    return {"season_id": season_id, "as_of": as_of, "label": protected_label,
            "protected_starts_on": protected_starts_on,
            "protected_ends_on": protected_ends_on, "buffer_days": buffer_days,
            "ok": protected_result.ok, "checked": protected_result.protected_checked,
            "exempt": protected_result.protected_exempt,
            "blockers": list(protected_result.blockers),
            "lines": [{"fixture_id": row.breach_fixture_id,
                       "competition": row.breach_competition, "on": row.breach_on.isoformat(),
                       "home_club": row.breach_home_club, "away_club": row.breach_away_club,
                       "zone": row.breach_zone} for row in protected_result.protected_lines]}


def season_calendar_density(repo: Repository, season_id: int, *, as_of: str,
                            window_days: int = 14,
                            max_in_window: int = 4) -> dict[str, object]:
    """Combined-calendar density per club from ``as_of``."""
    density_fixtures = _require_fixtures(_dated_fixtures(repo, season_id, from_day=as_of),
                                         "calendar_density_no_fixtures", season_id, as_of)
    density_board = density_lines(density_fixtures, window_days=window_days,
                                  max_in_window=max_in_window)
    return {"season_id": season_id, "as_of": as_of, "window_days": window_days,
            "max_in_window": max_in_window, "clubs": len(density_board),
            "dense_clubs": sum(1 for row in density_board if row.density_verdict == "dense"),
            "lines": [{"club": row.density_club, "fixtures": row.density_fixtures,
                       "competitions": list(row.density_competitions),
                       "first_on": row.density_first_on.isoformat(),
                       "last_on": row.density_last_on.isoformat(),
                       "span_days": row.density_span_days,
                       "busiest_window": row.density_busiest_window,
                       "busiest_starts_on": row.density_busiest_starts_on.isoformat(),
                       "cross_share_basis_points": row.density_cross_share_basis_points,
                       "verdict": row.density_verdict} for row in density_board]}


def season_free_dates(repo: Repository, season_id: int, *, from_on: str, to_on: str,
                      club: str = "", other_club: str = "", min_rest_days: int = 2,
                      limit: int = 10) -> dict[str, object]:
    """Harmonised candidate dates clear of every competition.

    The whole season calendar is judged, not only fixtures
    inside the range, because a fixture just outside it still
    binds the rest rule at the range edge.
    """
    free_fixtures = _require_fixtures(_dated_fixtures(repo, season_id),
                                      "free_dates_no_fixtures", season_id, from_on)
    free_clubs = tuple(name for name in (club, other_club) if name)
    free_board = free_date_lines(free_fixtures,
        from_on=parse_date(from_on, field="from_on"),
        to_on=parse_date(to_on, field="to_on"), clubs=free_clubs,
        min_rest_days=min_rest_days, limit=limit)
    return {"season_id": season_id, "from_on": from_on, "to_on": to_on,
            "clubs": list(free_clubs), "min_rest_days": min_rest_days,
            "free_dates": len(free_board),
            "lines": [{"on": row.free_on.isoformat(), "weekday": row.free_weekday,
                       "clearance_days": row.free_clearance_days,
                       "nearest_on": row.free_nearest_on.isoformat(),
                       "verdict": row.free_verdict} for row in free_board]}


def season_postponement_displacement(repo: Repository, season_id: int, *, as_of: str,
                                     min_gap_days: int = 3) -> dict[str, object]:
    """Postponed fixtures and their cross-competition knock-on.

    A fixture carrying an original date different from its
    scheduled date was displaced, whether it still sits
    postponed or was rescheduled onto the new date; a season
    with none refuses rather than reporting a clear board.
    """
    displaced_calendar = _require_fixtures(_dated_fixtures(repo, season_id),
        "displacement_no_fixtures", season_id, as_of)
    displaced_originals = {int(row["id"]): str(row["originally_on"]) for row in
        repo.store.query(
            "SELECT f.id, f.originally_on FROM fixtures f"
            + FIXTURE_DIVISION_JOIN
            + " WHERE d.season_id = ? AND f.originally_on IS NOT NULL"
            " AND f.originally_on != f.scheduled_on"
            " AND f.status NOT IN ('cancelled','abandoned')", (season_id,))}
    displaced_postponed = [(row, parse_date(displaced_originals[row.harm_fixture_id],
                                            field="originally_on"))
                           for row in displaced_calendar
                           if row.harm_fixture_id in displaced_originals
                           and row.harm_on.isoformat() >= as_of]
    if not displaced_postponed:
        raise RefusalError("displacement_no_postponed",
            f"season {season_id} has no postponed fixtures from {as_of}")
    displaced_found = displacement_lines(displaced_postponed, displaced_calendar,
                                         min_gap_days=min_gap_days)
    return {"season_id": season_id, "as_of": as_of, "min_gap_days": min_gap_days,
            "postponed": len(displaced_found),
            "clashing": sum(1 for row in displaced_found
                            if row.displaced_verdict == "clashing"),
            "squeezed": sum(1 for row in displaced_found
                            if row.displaced_verdict == "squeezed"),
            "lines": [{"fixture_id": row.displaced_fixture_id,
                       "competition": row.displaced_competition,
                       "originally_on": row.displaced_originally_on.isoformat(),
                       "scheduled_on": row.displaced_scheduled_on.isoformat(),
                       "delay_days": row.displaced_delay_days,
                       "knock_on": row.displaced_knock_on,
                       "nearest_gap_days": row.displaced_nearest_gap_days,
                       "verdict": row.displaced_verdict} for row in displaced_found]}


def season_phase_overlap(repo: Repository, season_id: int, *, as_of: str) -> dict[str, object]:
    """Competition spans against the season window at ``as_of``."""
    phase_season = repo.get("season", season_id)
    phase_fixtures = _require_fixtures(_dated_fixtures(repo, season_id),
                                       "phase_overlap_no_fixtures", season_id, as_of)
    phase_board = phase_lines(phase_fixtures,
        season_starts_on=parse_date(str(phase_season["starts_on"]), field="starts_on"),
        season_ends_on=parse_date(str(phase_season["ends_on"]), field="ends_on"))
    return {"season_id": season_id, "as_of": as_of, "season_starts_on":
            str(phase_season["starts_on"]),
            "season_ends_on": str(phase_season["ends_on"]),
            "competitions": len(phase_board),
            "outside_window": sum(1 for row in phase_board
                                  if row.phase_verdict == "outside_window"),
            "lines": [{"competition": row.phase_competition, "fixtures": row.phase_fixtures,
                       "first_on": row.phase_first_on.isoformat(),
                       "last_on": row.phase_last_on.isoformat(),
                       "span_days": row.phase_span_days,
                       "outside_window": row.phase_outside_window,
                       "max_overlap_days": row.phase_max_overlap_days,
                       "overlaps_with": row.phase_overlaps_with,
                       "verdict": row.phase_verdict} for row in phase_board]}
