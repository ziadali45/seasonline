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
