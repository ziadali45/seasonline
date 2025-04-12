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
        repo: Repository, setup: dict) -> None:  # seeded panel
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


def test_observation_reliability_pathway_boards_over_seeded_panel(
        repo: Repository, setup: dict) -> None:  # view boards
    from seasonline.official_development_views import (
        season_official_observation,
        season_official_pathway,
        season_official_reliability,
    )

    view_panel = _panel_season(repo, setup)
    obs_board = season_official_observation(repo, view_panel["season_id"], as_of="2026-09-30")
    obs_lines = obs_board["lines"]
    assert isinstance(obs_lines, list)
    obs_young = next(row for row in obs_lines if row["official"] == "Young Ref")
    assert obs_young["observed"] == 1 and obs_young["verdict"] == "observed"
    rel_board = season_official_reliability(repo, view_panel["season_id"], as_of="2026-09-30")
    rel_lines = rel_board["lines"]
    assert isinstance(rel_lines, list)
    assert all(row["reliability_bp"] == 10000 for row in rel_lines)
    path_board = season_official_pathway(repo, view_panel["season_id"], as_of="2026-09-30")
    path_lines = path_board["lines"]
    assert isinstance(path_lines, list) and path_board["blocked"] == 2
    assert all("licence:missing" in row["blockers"] for row in path_lines)


def test_pathway_board_reads_stored_licence_document_expiry(
        repo: Repository, setup: dict) -> None:  # licence expiry
    from seasonline.official_development_views import season_official_pathway

    licence_panel = _panel_season(repo, setup)
    repo.create("document", {"owner_type": "official",
        "owner_id": int(licence_panel["young"]["id"]), "title": "Young licence",
        "document_type": "licence", "issued_on": "2026-08-01",
        "expires_on": "2026-10-20", "reference": "LIC-YOUNG"},
        actor=ACTOR, at=AT, status="valid")  # stored licence
    licence_board = season_official_pathway(repo, licence_panel["season_id"],
                                            as_of="2026-09-30", licence_warn_days=30)
    pathway_licence_lines = licence_board["lines"]
    assert isinstance(pathway_licence_lines, list)
    licence_young = next(row for row in pathway_licence_lines if row["official"] == "Young Ref")
    assert licence_young["licence_days_left"] == 20
    assert "licence:expiring:20d" in licence_young["blockers"]
    licence_senior = next(row for row in pathway_licence_lines if row["official"] == "Senior Ref")
    assert licence_senior["licence_days_left"] is None
    assert "licence:missing" in licence_senior["blockers"]


def test_mentor_board_names_unmatched_mentee_without_senior_panel(
        repo: Repository, setup: dict) -> None:  # unmatched mentee
    from seasonline.official_development_adapters import season_official_mentors

    lone_young = make_official(repo, "Lone Young", qualification_level=2)
    lone_board = season_official_mentors(repo, int(setup["season"]["id"]),
                                         as_of="2026-09-30")
    lone_lines = lone_board["lines"]
    assert isinstance(lone_lines, list) and lone_board["paired"] == 0
    assert lone_lines[0]["mentee_id"] == int(lone_young["id"])
    assert lone_lines[0]["mentor"] is None
    assert lone_lines[0]["verdict"] == "unmatched"
    assert lone_lines[0]["reasons"] == ["no_eligible_mentor"]
