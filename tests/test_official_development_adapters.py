"""Development adapters over a seeded season panel."""

from seasonline.official_development_adapters import (
    season_official_fatigue,
    season_official_mentors,
    season_official_progression,
)
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, assign_official, make_fixture, make_official, refused


def _panel_season(repo: Repository, setup: dict) -> dict:
    """Young referee observed by a senior assessor on one fixture."""
    panel_fixture = make_fixture(repo, setup)
    panel_young = make_official(repo, "Young Ref", qualification_level=5, home_city="Leeds")
    panel_senior = make_official(repo, "Senior Ref", qualification_level=8, home_city="Leeds")
    panel_assignment = assign_official(repo, panel_fixture, panel_young)
    repo.domain_transition("official-assignment", int(panel_assignment["id"]),
                           "completed", ACTOR, AT)
    panel_assessor = assign_official(repo, panel_fixture, panel_senior,
                                     assignment_role="assessor")
    repo.domain_transition("official-assignment", int(panel_assessor["id"]),
                           "completed", ACTOR, AT)  # assessor completed
    return {"season_id": int(setup["season"]["id"]), "young": panel_young,
            "senior": panel_senior}


def test_progression_fatigue_mentor_boards_over_seeded_panel(
        repo: Repository, setup: dict) -> None:
    panel = _panel_season(repo, setup)
    prog_board = season_official_progression(repo, panel["season_id"], as_of="2026-09-30",
                                             min_completed=1, min_observed=1)
    assert prog_board["officials"] == 2 and prog_board["average_mark_basis"] == "not_stored"
    prog_lines = prog_board["lines"]
    assert isinstance(prog_lines, list)
    prog_young = next(row for row in prog_lines if row["official"] == "Young Ref")
    assert prog_young["completed"] == 1 and prog_young["observed"] == 1
    assert prog_young["average_mark_milli"] is None
    fat_board = season_official_fatigue(repo, panel["season_id"], as_of="2026-09-30")
    fat_lines = fat_board["lines"]
    assert isinstance(fat_lines, list)
    assert all(row["duties"] == 1 and row["verdict"] == "clear" for row in fat_lines)
    mentor_board = season_official_mentors(repo, panel["season_id"], as_of="2026-09-30")
    mentor_lines = mentor_board["lines"]
    assert isinstance(mentor_lines, list) and mentor_board["paired"] == 1
    assert mentor_lines[0]["mentee"] == "Young Ref"
    assert mentor_lines[0]["mentor"] == "Senior Ref"
    assert mentor_lines[0]["grade_gap"] == 3


def test_development_boards_refuse_empty_panel(
        repo: Repository, setup: dict) -> None:  # empty panel
    with refused("development_no_officials"):
        season_official_progression(repo, int(setup["season"]["id"]), as_of="2026-09-30")
