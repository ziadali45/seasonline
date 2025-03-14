"""Harmonisation adapters over a seeded two-division season."""

from seasonline.harmonisation_adapters import season_calendar_clashes
from seasonline.repository import Repository
from tests.factories import make_division, make_fixture, make_team, refused


def _two_division_season(repo: Repository, setup: dict) -> dict:
    """Premier plus Cup divisions sharing the Alpha club and venue."""
    season_id = int(setup["season"]["id"])
    cup = make_division(repo, season_id, name="Cup", tier=2)
    alpha_cup = make_team(repo, int(cup["id"]), "Alpha Cup", short_name="ALC",
                          club_name="Alpha")
    gamma_cup = make_team(repo, int(cup["id"]), "Gamma Cup", short_name="GAC",
                          club_name="Gamma")
    premier_fixture = make_fixture(repo, setup)
    cup_fixture = make_fixture(repo, setup, division_id=int(cup["id"]),
        home_team_id=int(alpha_cup["id"]), away_team_id=int(gamma_cup["id"]),
        scheduled_on="2026-09-05", kickoff_at="18:00", pitch=2)
    return {"season_id": season_id, "cup": cup, "alpha_cup": alpha_cup,
            "gamma_cup": gamma_cup, "league_fixture": premier_fixture,
            "cup_fixture": cup_fixture}


def test_calendar_clashes_board_over_seeded_season(repo: Repository, setup: dict) -> None:
    clash_season = _two_division_season(repo, setup)
    clash_board = season_calendar_clashes(repo, clash_season["season_id"], as_of="2026-09-01")
    assert clash_board["fixtures"] == 2 and clash_board["clashes"] == 2
    assert clash_board["club_clashes"] == 1 and clash_board["venue_clashes"] == 1
    assert clash_board["official_clashes"] == 0
    clash_lines = clash_board["lines"]
    assert isinstance(clash_lines, list)
    assert [(row["kind"], row["resource"]) for row in clash_lines] == [
        ("club", "Alpha"), ("venue", clash_lines[1]["resource"])]
    assert clash_lines[0]["competitions"] == ["Cup", "Premier"]
    assert clash_lines[0]["on"] == "2026-09-05"


def test_calendar_clashes_refuses_empty_calendar(repo: Repository, setup: dict) -> None:
    with refused("calendar_clashes_no_fixtures"):
        season_calendar_clashes(repo, int(setup["season"]["id"]), as_of="2026-09-01")


def test_protected_and_density_boards_over_seeded_season(repo: Repository, setup: dict) -> None:
    from seasonline.harmonisation_adapters import (
        season_calendar_density,
        season_protected_dates,
    )

    board_season = _two_division_season(repo, setup)
    protected_board = season_protected_dates(repo, board_season["season_id"],
        as_of="2026-09-01", protected_starts_on="2026-09-05",
        protected_ends_on="2026-09-06", protected_label="international break")
    assert protected_board["ok"] is False and protected_board["checked"] == 2
    assert protected_board["label"] == "international break"
    protected_lines = protected_board["lines"]
    assert isinstance(protected_lines, list) and len(protected_lines) == 2
    assert {row["zone"] for row in protected_lines} == {"window"}
    density_board = season_calendar_density(repo, board_season["season_id"],
                                            as_of="2026-09-01", window_days=14,
                                            max_in_window=1)
    assert density_board["clubs"] == 3 and density_board["dense_clubs"] == 1
    density_lines = density_board["lines"]
    assert isinstance(density_lines, list)
    assert density_lines[0]["club"] == "Alpha" and density_lines[0]["fixtures"] == 2
    assert density_lines[0]["verdict"] == "dense"


def test_free_dates_board_over_seeded_season(repo: Repository, setup: dict) -> None:
    from seasonline.harmonisation_adapters import season_free_dates

    free_season = _two_division_season(repo, setup)
    free_board = season_free_dates(repo, free_season["season_id"], from_on="2026-09-01",
                                   to_on="2026-09-20", club="Alpha", min_rest_days=2)
    assert free_board["clubs"] == ["Alpha"] and free_board["free_dates"] >= 1
    free_lines = free_board["lines"]
    assert isinstance(free_lines, list)
    assert all(row["clearance_days"] > 2 for row in free_lines)
    assert free_lines[0]["on"] == "2026-09-20" and free_lines[0]["clearance_days"] == 15


def test_displacement_and_phase_boards_over_seeded_season(repo: Repository, setup: dict) -> None:
    from seasonline import domain_scheduling
    from seasonline.harmonisation_adapters import (
        season_phase_overlap,
        season_postponement_displacement,
    )
    from tests.factories import ACTOR, AT, postpone_fixture

    moved_season = _two_division_season(repo, setup)
    postpone_fixture(repo, moved_season["league_fixture"], "waterlogged pitch")
    domain_scheduling.reschedule_fixture(repo, int(moved_season["league_fixture"]["id"]),
        scheduled_on="2026-09-07", kickoff_at="15:00", actor=ACTOR, at=AT)
    displaced_board = season_postponement_displacement(
        repo, moved_season["season_id"], as_of="2026-09-01", min_gap_days=3)
    assert displaced_board["postponed"] == 1 and displaced_board["squeezed"] == 1
    displaced_lines = displaced_board["lines"]
    assert isinstance(displaced_lines, list)
    assert displaced_lines[0]["delay_days"] == 2
    assert displaced_lines[0]["nearest_gap_days"] == 2
    assert displaced_lines[0]["verdict"] == "squeezed"
    phase_board = season_phase_overlap(repo, moved_season["season_id"], as_of="2026-09-01")
    assert phase_board["competitions"] == 2 and phase_board["outside_window"] == 0
    phase_lines = phase_board["lines"]
    assert isinstance(phase_lines, list)
    assert {row["competition"] for row in phase_lines} == {"Premier", "Cup"}


def test_calendar_clashes_name_shared_official(repo: Repository, setup: dict) -> None:
    from tests.factories import ACTOR, AT, assign_official, make_official

    official_season = _two_division_season(repo, setup)
    shared_official = make_official(repo, full_name="Shared Ref")
    for official_fixture in (official_season["league_fixture"],
                             official_season["cup_fixture"]):
        official_assignment = assign_official(repo, official_fixture, shared_official)
        repo.domain_transition("official-assignment", int(official_assignment["id"]),
                               "confirmed", ACTOR, AT)  # shared official
    official_board = season_calendar_clashes(repo, official_season["season_id"],
                                             as_of="2026-09-01")  # clash board
    assert official_board["official_clashes"] == 1
    official_lines = official_board["lines"]
    assert isinstance(official_lines, list)
    assert ("official", "Shared Ref") in [
        (row["kind"], row["resource"]) for row in official_lines]


def test_protected_dates_exempt_competition_counted(repo: Repository, setup: dict) -> None:
    from seasonline.harmonisation_adapters import season_protected_dates

    exempt_season = _two_division_season(repo, setup)
    exempt_board = season_protected_dates(
        repo, exempt_season["season_id"], as_of="2026-09-01",
        protected_starts_on="2026-09-05", protected_ends_on="2026-09-05",
        exempt_competition="Cup")
    assert exempt_board["exempt"] == 1 and exempt_board["ok"] is False
    exempt_lines = exempt_board["lines"]
    assert isinstance(exempt_lines, list) and len(exempt_lines) == 1
    assert exempt_lines[0]["competition"] == "Premier"
    assert exempt_board["blockers"] == [
        f"protected_window:{exempt_lines[0]['fixture_id']}"]


def test_free_dates_for_named_club_pair(repo: Repository, setup: dict) -> None:
    from seasonline.harmonisation_adapters import season_free_dates

    pair_season = _two_division_season(repo, setup)
    pair_board = season_free_dates(repo, pair_season["season_id"], from_on="2026-09-01",
                                   to_on="2026-09-30", club="Alpha", other_club="Beta",
                                   min_rest_days=2, limit=3)
    assert pair_board["clubs"] == ["Alpha", "Beta"]
    pair_lines = pair_board["lines"]
    assert isinstance(pair_lines, list) and len(pair_lines) == 3
    assert pair_lines[0]["on"] == "2026-09-30"
    assert pair_lines[0]["clearance_days"] == 25
    assert pair_lines[0]["verdict"] == "wide"
