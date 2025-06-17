"""Live development boards over a season's official panel.

Three batched queries however large the panel: officials with
their affiliated club, season appointments scheduled on or
before ``as_of`` with assessor presence resolved in SQL, and
licence documents for the pathway summary.  A season with no
officials refuses rather than reporting an empty panel as
developed.  Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board, verdict_count
from seasonline.errors import RefusalError
from seasonline.official_development import (
    DevAssignment,
    DevOfficialFact,
    fatigue_lines,
    progression_lines,
)
from seasonline.official_development_boards import mentor_lines
from seasonline.repository import Repository
from seasonline.sql_shapes import assignment_fixture_join
from seasonline.timeutil import parse_date


def development_facts(repo: Repository, season_id: int, *,
                      as_of: str) -> tuple[DevOfficialFact, ...]:
    """Panel facts at ``as_of``: officials plus season appointments.

    Observed means another official held a confirmed or
    completed assessor appointment on the same fixture; the
    assessor's own appointment is never observed by itself.
    """
    dev_season, dev_day = repo.season_at(season_id, as_of)
    dev_until = dev_day.isoformat()
    dev_panel = repo.store.query(
        "SELECT o.id, o.full_name, o.role, o.qualification_level, o.status, o.home_city,"
        " t.club_name AS affiliated_club, t.name AS affiliated_team FROM officials o"
        " LEFT JOIN teams t ON t.id = o.affiliated_team_id"
        " WHERE o.status != 'archived' ORDER BY o.full_name, o.id", ())  # panel
    if not dev_panel:
        raise RefusalError("development_no_officials",
                           "no officials are registered for development boards")
    dev_assignments: dict[int, list[DevAssignment]] = {}
    for dev_row in repo.store.query(
            "SELECT a.official_id, a.fixture_id, a.assignment_role, a.status AS dev_status,"
            " a.travel_km, a.confirmed_on, f.scheduled_on, d.name AS division, d.tier,"
            " EXISTS (SELECT 1 FROM official_assignments obs"
            "  WHERE obs.fixture_id = a.fixture_id AND obs.official_id != a.official_id"
            "  AND obs.assignment_role = 'assessor'"
            "  AND obs.status IN ('confirmed','completed')) AS observed"
            + assignment_fixture_join("d.season_id = ? AND f.scheduled_on <= ?")  # season
            + " ORDER BY a.official_id, f.scheduled_on, a.id",  # appointment order
            (int(dev_season["id"]), dev_until)):
        dev_assignments.setdefault(int(dev_row["official_id"]), []).append(DevAssignment(
            dev_fixture_id=int(dev_row["fixture_id"]),
            dev_on=parse_date(str(dev_row["scheduled_on"]), field="scheduled_on"),
            dev_division=str(dev_row["division"]), dev_tier=int(dev_row["tier"]),
            dev_assignment_role=str(dev_row["assignment_role"]),
            dev_assignment_status=str(dev_row["dev_status"]),
            dev_travel_km=int(dev_row["travel_km"] or 0),
            dev_observed=bool(dev_row["observed"]),
            dev_confirmed_on=(parse_date(str(dev_row["confirmed_on"]),
                                         field="confirmed_on")
                              if dev_row["confirmed_on"] else None)))
    return tuple(DevOfficialFact(dev_official_id=int(row["id"]),
        dev_name=str(row["full_name"]), dev_role=str(row["role"]),
        dev_grade=int(row["qualification_level"]), dev_status=str(row["status"]),
        dev_home_city=str(row["home_city"]) if row["home_city"] else None,
        dev_affiliated_club=(str(row["affiliated_club"] or row["affiliated_team"])
                             if row["affiliated_club"] or row["affiliated_team"] else None),
        dev_assignments=tuple(dev_assignments.get(int(row["id"]), ())))
        for row in dev_panel)


def season_official_progression(repo: Repository, season_id: int, *, as_of: str,
                                min_completed: int = 10,
                                min_observed: int = 3) -> dict[str, object]:
    """Grade-review readiness per official at ``as_of``."""
    prog_facts = development_facts(repo, season_id, as_of=as_of)
    prog_board = progression_lines(prog_facts, min_completed=min_completed,
                                   min_observed=min_observed)
    return season_board(season_id, as_of, officials=len(prog_board),
        average_mark_basis="not_stored",
        ready_for_review=verdict_count(prog_board, "prog_verdict", "ready_for_review"),
        lines=board_lines(prog_board, ("official_id", "prog_official_id"),
            ("official", "prog_official"), ("grade", "prog_grade"),
            ("next_grade", "prog_next_grade"), ("completed", "prog_completed"),
            ("required_completed", "prog_required_completed"), ("observed", "prog_observed"),
            ("required_observed", "prog_required_observed"),
            ("observed_share_bp", "prog_observed_share_bp"), ("highest_tier", "prog_highest_tier"),
            ("stretch_matches", "prog_stretch_matches"),
            ("average_mark_milli", "prog_average_mark_milli"), ("verdict", "prog_verdict"),
            ("blockers", lambda row: list(row.prog_blockers))))


def season_official_fatigue(repo: Repository, season_id: int, *, as_of: str,
                            window_days: int = 28, max_in_window: int = 6,  # fatigue
                            min_rest_days: int = 1) -> dict[str, object]:
    """Appointment load and fatigue per official at ``as_of``."""
    fat_facts = development_facts(repo, season_id, as_of=as_of)
    fat_board = fatigue_lines(fat_facts, as_of=parse_date(as_of, field="as_of"),
                              window_days=window_days, max_in_window=max_in_window,
                              min_rest_days=min_rest_days)
    return season_board(season_id, as_of, fatigue_window_days=window_days, officials=len(fat_board),
        fatigued=verdict_count(fat_board, "fat_verdict", "fatigued"),
        lines=board_lines(fat_board, ("official_id", "fat_official_id"),
            ("official", "fat_official"), ("duties", "fat_duties"),
            ("busiest_window", "fat_busiest_window"),
            ("busiest_starts_on", lambda row: (row.fat_busiest_starts_on.isoformat()
                                              if row.fat_busiest_starts_on else None)),
            ("travel_km", "fat_travel_km"), ("rest_breaches", "fat_rest_breaches"),
            ("shortest_gap_days", "fat_shortest_gap_days"),
            ("weekend_share_bp", "fat_weekend_share_bp"), ("verdict", "fat_verdict"),
            ("blockers", lambda row: list(row.fat_blockers))))


def season_official_mentors(repo: Repository, season_id: int, *, as_of: str,
                            mentee_max_grade: int = 5, min_grade_gap: int = 2,
                            max_mentees: int = 3) -> dict[str, object]:
    """Mentor pairing suggestions for developing officials."""
    mentor_facts = development_facts(repo, season_id, as_of=as_of)
    mentor_board = mentor_lines(mentor_facts, mentee_max_grade=mentee_max_grade,
                                min_grade_gap=min_grade_gap, max_mentees=max_mentees)
    return season_board(season_id, as_of, mentees=len(mentor_board),
        paired=verdict_count(mentor_board, "mentor_verdict", "paired"),
        lines=board_lines(mentor_board, ("mentee_id", "mentor_mentee_id"),
            ("mentee", "mentor_mentee"), ("mentee_grade", "mentor_mentee_grade"),
            ("mentor_id", "mentor_id"), ("mentor", "mentor_name"),
            ("mentor_grade", "mentor_grade"), ("grade_gap", "mentor_grade_gap"),
            ("score", "mentor_score"), ("verdict", "mentor_verdict"),
            ("reasons", lambda row: list(row.mentor_reasons))))
