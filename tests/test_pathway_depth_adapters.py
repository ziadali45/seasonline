"""Pathway depth adapters over seeded registrations."""

from seasonline.pathway_depth_adapters import season_band_transition
from seasonline.repository import Repository
from tests.factories import (
    board_lines,
    make_division,
    make_player,
    make_team,
    refused,
    register_approved,
)


def test_band_transition_board_over_banded_divisions(
        repo: Repository, setup: dict) -> None:
    season_id = int(setup["season"]["id"])
    repo.update("division", int(setup["division"]["id"]),
                {"max_age": 13}, actor="secretary", at="2026-08-01T09:00:00Z")
    older = make_division(repo, season_id, name="U16", max_age=15)
    older_team = make_team(repo, int(older["id"]), "Gamma")
    young = make_player(repo, "Young One", date_of_birth="2014-10-02")
    register_approved(repo, int(young["id"]), int(setup["teams"][0]["id"]))
    teen = make_player(repo, "Teen One", date_of_birth="2013-05-01")
    register_approved(repo, int(teen["id"]), int(setup["teams"][0]["id"]))
    senior = make_player(repo, "Senior One", date_of_birth="2011-05-01")
    register_approved(repo, int(senior["id"]), int(older_team["id"]))
    board = season_band_transition(repo, season_id, as_of="2026-09-01",
                                   cutoff_on="2027-09-01")
    assert board["players"] == 3 and board["outside_pathway"] == 0
    assert board["retained"] == 1 and board["moving_up"] == 1
    assert board["graduating"] == 1
    by_player = {row["player"]: row for row in board_lines(board)}
    assert by_player["Teen One"]["to_band"] == "U16"
    assert by_player["Senior One"]["verdict"] == "graduating"


def test_band_transition_refuses_without_bands(
        repo: Repository, setup: dict) -> None:
    with refused("transition_no_bands_declared"):
        season_band_transition(repo, int(setup["season"]["id"]),
                               as_of="2026-09-01")


def test_pathway_parity_board_over_divisions(
        repo: Repository, setup: dict) -> None:
    from seasonline.pathway_depth_adapters import season_pathway_parity
    from tests.factories import make_fixture

    season_id = int(setup["season"]["id"])
    make_division(repo, season_id, name="Reserve", tier=2)
    player = make_player(repo, "Parity One", date_of_birth="2004-03-10")
    register_approved(repo, int(player["id"]), int(setup["teams"][0]["id"]))
    make_fixture(repo, setup)
    board = season_pathway_parity(repo, season_id, as_of="2026-09-01")
    assert board["target_basis_points"] == 5000
    assert board["total_players"] == 1 and board["total_fixtures"] == 1
    by_division = {row["division"]: row for row in board_lines(board)}
    assert by_division["Premier"]["player_share_bp"] == 10000
    assert by_division["Premier"]["verdict"] == "above_target"
    assert by_division["Reserve"]["verdict"] == "below_target"
    assert board["below_target"] == 1


def test_team_age_balance_board(repo: Repository, setup: dict) -> None:
    from seasonline.pathway_depth_adapters import team_age_balance

    season_id = int(setup["season"]["id"])
    repo.update("division", int(setup["division"]["id"]),
                {"min_age": 12, "max_age": 14},
                actor="secretary", at="2026-08-01T09:00:00Z")
    for name, born in (("Young A", "2014-03-10"), ("Mid A", "2013-03-10"),
                       ("Old A", "2012-03-10")):
        player = make_player(repo, name, date_of_birth=born)
        register_approved(repo, int(player["id"]),
                          int(setup["teams"][0]["id"]))
    board = team_age_balance(repo, int(setup["teams"][0]["id"]),
                             season_id=season_id, as_of="2026-09-01")
    assert board["squad"] == 3 and board["outside_band"] == 0
    assert board["verdict"] == "balanced"
    assert [row["age"] for row in board_lines(board)] == [12, 13, 14]


def test_team_age_balance_refuses_without_band(
        repo: Repository, setup: dict) -> None:
    from seasonline.pathway_depth_adapters import team_age_balance

    with refused("balance_no_age_band"):
        team_age_balance(repo, int(setup["teams"][0]["id"]),
                         season_id=int(setup["season"]["id"]),
                         as_of="2026-09-01")
