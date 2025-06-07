"""Live integrity boards over a season's stored rows.

Scores, half scores, late-event minutes, assignments, cases
and fixture statuses are stored; thresholds are declared
parameters echoed in every board.  A season with no fixtures
refuses rather than reporting a clean integrity picture.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board, verdict_count
from seasonline.errors import RefusalError
from seasonline.integrity_boards import (
    ConflictFact,
    DisciplineFact,
    DisciplineLine,
    MovementFact,
    conflict_lines,
    declaration_coverage,
    discipline_lines,
    movement_lines,
)
from seasonline.integrity_monitor import (
    PairingFact,
    ResultFact,
    checked_pattern_thresholds,
    pairing_lines,
    pattern_lines,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    ASSIGNMENT_FIXTURE_JOIN,
    FIXTURE_DIVISION_JOIN,
    FIXTURE_TEAMS_JOIN,
    FIXTURES_WITH_DIVISION,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

# Discipline count columns shared by the club and referee readings:
# decided/open split, deducted points and fines in USD cents, so
# the two subjects can never be counted by different rules.
_DISCIPLINE_COUNTS = (
    " COUNT(DISTINCT CASE WHEN c.status = 'decided' THEN c.id END) AS decided,"
    " COUNT(DISTINCT CASE WHEN c.status IN ('reported','charged','hearing','appealed')"
    " THEN c.id END) AS open_cases,"
    " COALESCE(SUM(c.points_deducted), 0) AS points,"
    " COALESCE(SUM(c.fine_cents), 0) AS fines,")
# Referee-only live assignments: the scope both official boards read.
_REFEREE_SCOPE = (" AND a.assignment_role = 'referee'"
                  " AND a.status IN ('offered','confirmed','completed')")


def _result_facts(repo: Repository, season_id: int,
                  as_of: str) -> tuple[ResultFact, ...]:
    """Stored scoreline facts for the season by ``as_of``."""
    _resultfacts_season, _resultfacts_day = repo.season_at(season_id, as_of)
    result_rows = repo.store.query(
        "SELECT f.id AS fixture_id, d.name AS division, f.scheduled_on,"
        " f.status, h.name AS home_name, h.club_name AS home_club,"
        " a.name AS away_name, a.club_name AS away_club,"
        " r.home_score, r.away_score, r.home_half_score, r.away_half_score,"
        " r.status AS result_status," " COALESCE(SUM(e.event_type IN ('goal','penalty')"
        " AND e.minute >= 75 AND e.team_id = f.home_team_id), 0) AS late_home,"
        " COALESCE(SUM(e.event_type IN ('goal','penalty')"
        " AND e.minute >= 75 AND e.team_id = f.away_team_id), 0) AS late_away"
        + FIXTURES_WITH_DIVISION + FIXTURE_TEAMS_JOIN
        + " LEFT JOIN results r ON r.fixture_id = f.id AND r.status != 'void'"
        " LEFT JOIN match_events e ON e.fixture_id = f.id AND e.status != 'void'"
        " WHERE d.season_id = ? AND f.scheduled_on <= ?"
        " GROUP BY f.id ORDER BY f.scheduled_on, f.id", (season_id, as_of))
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
        res_result_status=row["result_status"]) for row in result_rows)


def season_result_patterns(repo: Repository, season_id: int, *, as_of: str,
                           blowout_margin: int = 4, outlier_bp: int = 20000,
                           late_flurry_goals: int = 3) -> dict[str, object]:
    """Unusual scoreline patterns per played fixture."""
    checked_pattern_thresholds(blowout_margin=blowout_margin, outlier_bp=outlier_bp,
                               late_flurry_goals=late_flurry_goals)
    result_facts = _result_facts(repo, season_id, as_of)
    if not result_facts:
        return season_board(season_id, as_of, blowout_margin=blowout_margin,
            outlier_bp=outlier_bp, late_flurry_goals=late_flurry_goals,
            fixtures=0, flagged=0, unmeasured=0, lines=[])
    result_board = pattern_lines(result_facts,
                          blowout_margin=blowout_margin, outlier_bp=outlier_bp,
                          late_flurry_goals=late_flurry_goals)
    return season_board(season_id, as_of, blowout_margin=blowout_margin,
        outlier_bp=outlier_bp, late_flurry_goals=late_flurry_goals,
        fixtures=len(result_board), flagged=verdict_count(result_board, "pat_verdict", "flagged"),
        unmeasured=verdict_count(result_board, "pat_verdict", "unmeasured"),
        lines=board_lines(result_board, ("fixture_id", "pat_fixture_id"),
            ("division", "pat_division"), ("home", "pat_home"), ("away", "pat_away"),
            ("on", lambda row: row.pat_on.isoformat()),
            ("home_score", "pat_home_score"), ("away_score", "pat_away_score"),
            ("margin", "pat_margin"), ("total_goals", "pat_total_goals"),
            ("median_total", "pat_median_total"), ("median_margin", "pat_median_margin"),
            ("late_goals", "pat_late_goals"), ("half_recorded", "pat_half_recorded"),
            ("flags", lambda row: list(row.pat_flags)),
            ("severity", "pat_severity"),
            ("verdict", "pat_verdict")))


def season_official_pairings(repo: Repository, season_id: int, *, as_of: str,
                             min_appointments: int = 3,
                             concentrated_bp: int = 4000) -> dict[str, object]:
    """Referee-club repeat pairing concentration for the season."""
    _officialpairings_season, _officialpairings_day = repo.season_at(season_id, as_of)
    rows = repo.store.query("SELECT o.id AS official_id, o.full_name,"
        " COALESCE(t.club_name, t.name) AS club, COUNT(*) AS appointments,"
        " SUM(t.id = f.home_team_id) AS home_appointments,"
        " MAX(COALESCE(at.club_name, at.name) = COALESCE(t.club_name, t.name))"
        " AS affiliated" " FROM official_assignments a JOIN officials o ON o.id = a.official_id"
        " LEFT JOIN teams at ON at.id = o.affiliated_team_id"
        + ASSIGNMENT_FIXTURE_JOIN + FIXTURE_DIVISION_JOIN
        + " JOIN teams t ON t.id IN (f.home_team_id, f.away_team_id)"
        " WHERE d.season_id = ? AND f.scheduled_on <= ?" + _REFEREE_SCOPE
        + " GROUP BY o.id, club ORDER BY o.full_name, club", (season_id, as_of))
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
        lines=board_lines(board, ("official_id", "pair_official_id"),
            ("official", "pair_official"), ("club", "pair_club"),
            ("appointments", "pair_appointments"), ("official_total", "pair_official_total"),
            ("share_basis_points", "pair_share_basis_points"),
            ("home_share_basis_points", "pair_home_share_basis_points"),
            ("affiliated", "pair_affiliated"),
            ("flags", lambda row: list(row.pair_flags)),
            ("verdict", "pair_verdict")))


def season_discipline_anomalies(repo: Repository, season_id: int, *, as_of: str,
                                min_cases: int = 3, anomaly_bp: int = 20000,
                                open_floor: int = 2) -> dict[str, object]:
    """Discipline anomaly by club and by appointed referee."""
    _disciplineanomalies_season, _disciplineanomalies_day = repo.season_at(season_id, as_of)
    club_rows = repo.store.query(
        "SELECT COALESCE(t.club_name, t.name) AS club,"
        " COUNT(DISTINCT c.id) AS cases," + _DISCIPLINE_COUNTS
        + " (SELECT COUNT(*) FROM fixtures f JOIN divisions fd ON fd.id = f.division_id"
        " JOIN teams ft ON ft.id IN (f.home_team_id, f.away_team_id)"
        " WHERE fd.season_id = ? AND COALESCE(ft.club_name, ft.name)"
        " = COALESCE(t.club_name, t.name) AND f.scheduled_on <= ?) AS fixtures"
        " FROM teams t JOIN divisions d ON d.id = t.division_id"
        " LEFT JOIN discipline_cases c ON c.team_id = t.id AND c.reported_on <= ?"
        " WHERE d.season_id = ? GROUP BY club ORDER BY club",
        (season_id, as_of, as_of, season_id))
    if not club_rows:
        raise RefusalError("discipline_anomalies_no_clubs",
                           f"season {season_id} has no clubs")
    official_rows = repo.store.query(
        "SELECT o.full_name AS official, COUNT(DISTINCT c.id) AS cases,"
        + _DISCIPLINE_COUNTS + " COUNT(DISTINCT a.fixture_id) AS fixtures"
        " FROM official_assignments a JOIN officials o ON o.id = a.official_id"
        + ASSIGNMENT_FIXTURE_JOIN + FIXTURE_DIVISION_JOIN
        + " LEFT JOIN discipline_cases c ON c.fixture_id = f.id AND c.reported_on <= ?"
        " WHERE d.season_id = ? AND f.scheduled_on <= ?" + _REFEREE_SCOPE
        + " GROUP BY o.id ORDER BY o.full_name", (as_of, season_id, as_of))

    def facts(rows: list[Row], key: str) -> tuple[DisciplineFact, ...]:
        return tuple(DisciplineFact(disc_subject=str(row[key]),
            disc_cases=int(row["cases"] or 0), disc_decided=int(row["decided"] or 0),
            disc_open=int(row["open_cases"] or 0),
            disc_points_deducted=int(row["points"] or 0),
            disc_fine_cents=int(row["fines"] or 0),
            disc_fixtures=int(row["fixtures"] or 0)) for row in rows)

    def lines(rows: tuple[DisciplineLine, ...]) -> list[dict[str, object]]:
        return [{"subject": row.disc_subject, "cases": row.disc_cases,
                 "decided": row.disc_decided, "open": row.disc_open,
                 "points_deducted": row.disc_points_deducted,
                 "fine_cents": row.disc_fine_cents,
                 "cases_per_fixture_bp": row.disc_cases_per_fixture_bp,
                 "median_cases": row.disc_median_cases,
                 "share_basis_points": row.disc_share_basis_points,
                 "flags": list(row.disc_flags), "verdict": row.disc_verdict}
                for row in rows]

    club_board = discipline_lines(facts(club_rows, "club"), min_cases=min_cases,
                                  anomaly_bp=anomaly_bp, open_floor=open_floor)
    official_board = discipline_lines(facts(official_rows, "official"),
        min_cases=min_cases, anomaly_bp=anomaly_bp, open_floor=open_floor) \
        if official_rows else ()
    return season_board(season_id, as_of, min_cases=min_cases, anomaly_bp=anomaly_bp,
        open_floor=open_floor, clubs=len(club_board),
        flagged_clubs=verdict_count(club_board, "disc_verdict", "flagged"),
        flagged_officials=verdict_count(official_board, "disc_verdict", "flagged"),
        officials=lines(official_board), lines=lines(club_board))


def season_movement_patterns(repo: Repository, season_id: int, *, as_of: str,
                             min_disrupted: int = 2,
                             disruption_bp: int = 2500) -> dict[str, object]:
    """Postponement and forfeit pattern per club."""
    _movementpatterns_season, _movementpatterns_day = repo.season_at(season_id, as_of)
    movement_rows = repo.store.query(
        "SELECT COALESCE(t.club_name, t.name) AS club, COUNT(*) AS fixtures,"
        " SUM(f.status = 'postponed') AS postponed,"
        " SUM(f.status = 'forfeited') AS forfeited,"
        " SUM(f.status = 'abandoned') AS abandoned,"
        " SUM(f.originally_on IS NOT NULL AND f.originally_on != f.scheduled_on)"
        " AS moved,"
        " SUM(f.status = 'postponed' AND (f.postponed_reason IS NULL"
        " OR TRIM(f.postponed_reason) = '')) AS reason_missing" + FIXTURES_WITH_DIVISION
        + " JOIN teams t ON t.id IN (f.home_team_id, f.away_team_id)"
        " WHERE d.season_id = ? AND f.scheduled_on <= ?"
        " AND f.status != 'cancelled' GROUP BY club ORDER BY club",
        (season_id, as_of))
    if not movement_rows:
        return season_board(season_id, as_of, min_disrupted=min_disrupted,
            disruption_bp=disruption_bp, clubs=0, flagged=0, lines=[])
    movement_board = movement_lines(tuple(MovementFact(move_club=str(row["club"]),
        move_fixtures=int(row["fixtures"] or 0),
        move_postponed=int(row["postponed"] or 0),
        move_forfeited=int(row["forfeited"] or 0),
        move_abandoned=int(row["abandoned"] or 0),
        move_moved=int(row["moved"] or 0),
        move_reason_missing=int(row["reason_missing"] or 0)) for row in movement_rows),
        min_disrupted=min_disrupted, disruption_bp=disruption_bp)
    return season_board(season_id, as_of, min_disrupted=min_disrupted,
        disruption_bp=disruption_bp, clubs=len(movement_board),
        flagged=verdict_count(movement_board, "move_verdict", "flagged"),
        lines=board_lines(movement_board, ("club", "move_club"), ("fixtures", "move_fixtures"),
            ("postponed", "move_postponed"), ("forfeited", "move_forfeited"),
            ("abandoned", "move_abandoned"), ("moved", "move_moved"),
            ("disrupted", "move_disrupted"), ("disruption_basis_points", "move_disruption_bp"),
            ("flags", lambda row: list(row.move_flags)), ("verdict", "move_verdict")))


def season_conflict_register(repo: Repository, season_id: int, *, as_of: str,
                             declared_declarations: int = 0) -> dict[str, object]:
    """Conflict register audit over the appointed official panel.

    Affiliation is stored; betting and interest declarations are
    not, so ``declared_declarations`` is the operator's declared
    count of declarations held outside the system, echoed with
    its exact coverage of the panel rather than stored here.
    """
    _conflictregister_season, _conflictregister_day = repo.season_at(season_id, as_of)
    conflict_rows = repo.store.query("SELECT o.id AS official_id, o.full_name,"
        " COALESCE(at.club_name, at.name) AS affiliated_club,"
        " COUNT(DISTINCT a.id) AS appointments,"
        " COUNT(DISTINCT CASE WHEN COALESCE(t.club_name, t.name)"
        " = COALESCE(at.club_name, at.name) THEN a.id END)"
        " AS affiliated_appointments"
        " FROM officials o LEFT JOIN teams at ON at.id = o.affiliated_team_id"
        " LEFT JOIN official_assignments a ON a.official_id = o.id"
        " AND a.status IN ('offered','confirmed','completed')"
        " LEFT JOIN fixtures f ON f.id = a.fixture_id AND f.scheduled_on <= ?"
        " LEFT JOIN divisions d ON d.id = f.division_id AND d.season_id = ?"
        " LEFT JOIN teams t ON t.id IN (f.home_team_id, f.away_team_id)"
        " WHERE o.status = 'active' AND (a.id IS NULL OR d.id IS NOT NULL)"
        " GROUP BY o.id ORDER BY o.full_name", (as_of, season_id))
    if not conflict_rows:
        raise RefusalError("conflict_register_no_officials",
                           "no active officials on the panel")
    conflict_board = conflict_lines(tuple(ConflictFact(
        conf_official_id=int(row["official_id"]), conf_official=str(row["full_name"]),
        conf_affiliated_club=row["affiliated_club"],
        conf_appointments=int(row["appointments"] or 0),
        conf_affiliated_appointments=int(row["affiliated_appointments"] or 0))
        for row in conflict_rows))
    coverage, coverage_verdict = declaration_coverage(len(conflict_board), declared_declarations)
    return season_board(season_id, as_of,
        declared_declarations=declared_declarations,
        declarations_basis="declared_not_stored", officials=len(conflict_board),
        affiliated=sum(1 for row in conflict_board if row.conf_affiliated_club),
        flagged=verdict_count(conflict_board, "conf_verdict", "flagged"),
        coverage_basis_points=coverage, coverage_verdict=coverage_verdict,
        lines=board_lines(conflict_board, ("official_id", "conf_official_id"),
            ("official", "conf_official"), ("affiliated_club", "conf_affiliated_club"),
            ("appointments", "conf_appointments"),
            ("affiliated_appointments", "conf_affiliated_appointments"),
            ("flags", lambda row: list(row.conf_flags)), ("verdict", "conf_verdict")))
