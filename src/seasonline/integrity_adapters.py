"""Live integrity boards over a season's stored rows.

Scores, half scores, late-event minutes, assignments, cases
and fixture statuses are stored; thresholds are declared
parameters echoed in every board.  A season with no fixtures
refuses rather than reporting a clean integrity picture.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import season_board, verdict_count
from seasonline.errors import RefusalError
from seasonline.integrity_monitor import PairingFact, ResultFact, pairing_lines, pattern_lines
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_TEAMS_JOIN, FIXTURES_WITH_DIVISION
from seasonline.timeutil import parse_date


def _result_facts(repo: Repository, season_id: int, as_of: str,
                  code: str) -> tuple[ResultFact, ...]:
    """Stored scoreline facts for the season, refusing empty."""
    repo.get("season", season_id)
    parse_date(as_of, field="as_of")
    rows = repo.store.query(
        "SELECT f.id AS fixture_id, d.name AS division, f.scheduled_on,"
        " f.status, h.name AS home_name, h.club_name AS home_club,"
        " a.name AS away_name, a.club_name AS away_club,"
        " r.home_score, r.away_score, r.home_half_score, r.away_half_score,"
        " r.status AS result_status,"
        " COALESCE(SUM(e.event_type IN ('goal','penalty')"
        " AND e.minute >= 75 AND e.team_id = f.home_team_id), 0) AS late_home,"
        " COALESCE(SUM(e.event_type IN ('goal','penalty')"
        " AND e.minute >= 75 AND e.team_id = f.away_team_id), 0) AS late_away"
        + FIXTURES_WITH_DIVISION + FIXTURE_TEAMS_JOIN
        + " LEFT JOIN results r ON r.fixture_id = f.id AND r.status != 'void'"
        " LEFT JOIN match_events e ON e.fixture_id = f.id AND e.status != 'void'"
        " WHERE d.season_id = ? AND f.scheduled_on <= ?"
        " GROUP BY f.id ORDER BY f.scheduled_on, f.id", (season_id, as_of))
    if not rows:
        raise RefusalError(code, f"season {season_id} has no fixtures by {as_of}")
    return tuple(ResultFact(res_fixture_id=int(row["fixture_id"]),
        res_division=str(row["division"]),
        res_home=str(row["home_club"] or row["home_name"]),
        res_away=str(row["away_club"] or row["away_name"]),
        res_on=parse_date(str(row["scheduled_on"]), field="scheduled_on"),
        res_status=str(row["status"]),
        res_home_score=row["home_score"], res_away_score=row["away_score"],
        res_home_half=row["home_half_score"], res_away_half=row["away_half_score"],
        res_late_home_goals=int(row["late_home"] or 0),
        res_late_away_goals=int(row["late_away"] or 0),
        res_result_status=row["result_status"]) for row in rows)


def season_result_patterns(repo: Repository, season_id: int, *, as_of: str,
                           blowout_margin: int = 4, outlier_bp: int = 20000,
                           late_flurry_goals: int = 3) -> dict[str, object]:
    """Unusual scoreline patterns per played fixture."""
    board = pattern_lines(_result_facts(repo, season_id, as_of,
                                        "result_patterns_no_fixtures"),
                          blowout_margin=blowout_margin, outlier_bp=outlier_bp,
                          late_flurry_goals=late_flurry_goals)
    return season_board(season_id, as_of, blowout_margin=blowout_margin,
        outlier_bp=outlier_bp, late_flurry_goals=late_flurry_goals,
        fixtures=len(board), flagged=verdict_count(board, "pat_verdict", "flagged"),
        unmeasured=verdict_count(board, "pat_verdict", "unmeasured"),
        lines=[{"fixture_id": row.pat_fixture_id, "division": row.pat_division,
                "home": row.pat_home, "away": row.pat_away,
                "on": row.pat_on.isoformat(), "home_score": row.pat_home_score,
                "away_score": row.pat_away_score, "margin": row.pat_margin,
                "total_goals": row.pat_total_goals,
                "median_total": row.pat_median_total,
                "median_margin": row.pat_median_margin,
                "late_goals": row.pat_late_goals,
                "half_recorded": row.pat_half_recorded,
                "flags": list(row.pat_flags), "severity": row.pat_severity,
                "verdict": row.pat_verdict} for row in board])


def season_official_pairings(repo: Repository, season_id: int, *, as_of: str,
                             min_appointments: int = 3,
                             concentrated_bp: int = 4000) -> dict[str, object]:
    """Referee-club repeat pairing concentration for the season."""
    repo.get("season", season_id)
    parse_date(as_of, field="as_of")
    rows = repo.store.query(
        "SELECT o.id AS official_id, o.full_name,"
        " COALESCE(t.club_name, t.name) AS club, COUNT(*) AS appointments,"
        " SUM(t.id = f.home_team_id) AS home_appointments,"
        " MAX(COALESCE(at.club_name, at.name) = COALESCE(t.club_name, t.name))"
        " AS affiliated"
        " FROM official_assignments a JOIN officials o ON o.id = a.official_id"
        " LEFT JOIN teams at ON at.id = o.affiliated_team_id"
        " JOIN fixtures f ON f.id = a.fixture_id"
        " JOIN divisions d ON d.id = f.division_id"
        " JOIN teams t ON t.id IN (f.home_team_id, f.away_team_id)"
        " WHERE d.season_id = ? AND f.scheduled_on <= ?"
        " AND a.assignment_role = 'referee'"
        " AND a.status IN ('offered', 'confirmed', 'completed')"
        " GROUP BY o.id, club ORDER BY o.full_name, club", (season_id, as_of))
    if not rows:
        return season_board(season_id, as_of, min_appointments=min_appointments,
            concentrated_bp=concentrated_bp, pairings=0, flagged=0, lines=[])
    board = pairing_lines(tuple(PairingFact(
        pair_official_id=int(row["official_id"]), pair_official=str(row["full_name"]),
        pair_club=str(row["club"]), pair_appointments=int(row["appointments"]),
        pair_home_appointments=int(row["home_appointments"] or 0),
        pair_affiliated=bool(row["affiliated"])) for row in rows),
        min_appointments=min_appointments, concentrated_bp=concentrated_bp)
    return season_board(season_id, as_of, min_appointments=min_appointments,
        concentrated_bp=concentrated_bp, pairings=len(board),
        flagged=verdict_count(board, "pair_verdict", "flagged"),
        lines=[{"official_id": row.pair_official_id, "official": row.pair_official,
                "club": row.pair_club, "appointments": row.pair_appointments,
                "official_total": row.pair_official_total,
                "share_basis_points": row.pair_share_basis_points,
                "home_share_basis_points": row.pair_home_share_basis_points,
                "affiliated": row.pair_affiliated, "flags": list(row.pair_flags),
                "verdict": row.pair_verdict} for row in board])
