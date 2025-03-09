"""Welfare adapters over seeded locked sheets."""

from seasonline.repository import Repository
from seasonline.welfare_adapters import season_player_load
from tests.factories import (
    lock_sheet,
    make_fixture,
    refused,
    registered_squad,
    submit_sheet,
)


def _locked_sheet_season(repo: Repository, setup: dict) -> dict:
    """Alpha sheet locked for the opening fixture, two starters."""
    alpha = setup["teams"][0]
    starters = registered_squad(repo, alpha, ("Alex Star", "Ben Wing"), cleared=True)
    opening_fixture = make_fixture(repo, setup)
    sheet = submit_sheet(repo, opening_fixture, alpha, starters)
    lock_sheet(repo, sheet)
    return {"season_id": int(setup["season"]["id"]), "alpha": alpha,
            "starters": starters, "fixture": opening_fixture}


def test_player_load_board_over_locked_sheets(repo: Repository, setup: dict) -> None:
    load_season = _locked_sheet_season(repo, setup)
    load_board = season_player_load(repo, load_season["season_id"], as_of="2026-09-20")
    assert load_board["players"] == 2 and load_board["overloaded"] == 0
    load_lines = load_board["lines"]
    assert isinstance(load_lines, list)
    assert {row["player"] for row in load_lines} == {"Alex Star", "Ben Wing"}
    assert all(row["minutes"] == 90 and row["starts"] == 1 for row in load_lines)
    assert all(row["verdict"] == "clear" for row in load_lines)


def test_player_load_refuses_without_locked_sheets(repo: Repository, setup: dict) -> None:
    with refused("welfare_no_locked_sheets"):
        season_player_load(repo, int(setup["season"]["id"]), as_of="2026-09-20")
