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


def _locked_sheet_season(repo: Repository, setup: dict,
                         bench_names: tuple[str, ...] = ()) -> dict:
    """Alpha sheet locked for the opening fixture, two starters."""
    alpha = setup["teams"][0]
    starters = registered_squad(repo, alpha, ("Alex Star", "Ben Wing"), cleared=True)
    bench = registered_squad(repo, alpha, bench_names, cleared=True) if bench_names else []
    opening_fixture = make_fixture(repo, setup)
    sheet = submit_sheet(repo, opening_fixture, alpha, starters, bench)
    lock_sheet(repo, sheet)
    return {"season_id": int(setup["season"]["id"]), "alpha": alpha,
            "starters": starters, "bench": bench, "fixture": opening_fixture}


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


def test_player_congestion_and_rest_boards(repo: Repository, setup: dict) -> None:
    from seasonline.welfare_adapters import season_player_congestion, season_player_rest

    welfare_season = _locked_sheet_season(repo, setup)
    congested_board = season_player_congestion(repo, welfare_season["season_id"],
                                               as_of="2026-09-20", window_days=7,
                                               max_matches=3)
    assert congested_board["players"] == 2 and congested_board["congested"] == 0
    congested_lines = congested_board["lines"]
    assert isinstance(congested_lines, list)
    assert all(row["matches"] == 1 and row["busiest_minutes"] == 90
               for row in congested_lines)
    rest_board = season_player_rest(repo, welfare_season["season_id"], as_of="2026-09-20")
    assert rest_board["players"] == 2 and rest_board["breaching"] == 0
    rest_lines = rest_board["lines"]
    assert isinstance(rest_lines, list)
    assert all(row["verdict"] == "single" and row["minimum_gap_days"] is None
               for row in rest_lines)


def test_team_rotation_depth_board(repo: Repository, setup: dict) -> None:
    from seasonline.welfare_adapters import team_rotation_depth

    rotation_season = _locked_sheet_season(repo, setup)
    rotation_board = team_rotation_depth(repo, int(rotation_season["alpha"]["id"]),
        season_id=rotation_season["season_id"], as_of="2026-09-20", thin_starters=13)
    assert rotation_board["registered"] == 2 and rotation_board["sheets"] == 1
    assert rotation_board["distinct_starters"] == 2
    assert rotation_board["ever_present"] == 2 and rotation_board["unused_registered"] == 0
    assert rotation_board["verdict"] == "thin"


def test_youth_and_return_boards_over_seeded_season(repo: Repository, setup: dict) -> None:
    from seasonline.welfare_adapters import season_return_readiness, season_youth_load

    board_season = _locked_sheet_season(repo, setup)
    youth_board = season_youth_load(repo, board_season["season_id"], as_of="2026-09-20",
                                    youth_age=23, max_minutes=60, max_appearances=30)
    assert youth_board["youth_players"] == 2 and youth_board["over_cap"] == 2
    youth_lines = youth_board["lines"]
    assert isinstance(youth_lines, list)
    assert all(row["minutes"] == 90 and row["minutes_over"] == 30 for row in youth_lines)
    return_board = season_return_readiness(
        repo, board_season["season_id"], as_of="2026-09-20")
    assert return_board["players"] == 2 and return_board["ready"] == 2
    assert return_board["blocked"] == 0


def test_player_load_credits_substitution_minutes(repo: Repository, setup: dict) -> None:
    from tests.factories import ACTOR, AT, record_substitution

    change_season = _locked_sheet_season(repo, setup, bench_names=("Cal Sub",))
    change_alpha = change_season["alpha"]
    change_bench = change_season["bench"]
    repo.domain_transition("fixture", int(change_season["fixture"]["id"]),
                           "confirmed", ACTOR, AT)  # fixture in play
    record_substitution(repo, change_season["fixture"], change_alpha,
                        change_season["starters"][1], change_bench[0], 63)
    change_board = season_player_load(repo, change_season["season_id"], as_of="2026-09-20")
    change_lines = change_board["lines"]
    assert isinstance(change_lines, list)
    change_by_name = {row["player"]: row for row in change_lines}
    assert change_by_name["Alex Star"]["minutes"] == 90
    assert change_by_name["Ben Wing"]["minutes"] == 63
    assert change_by_name["Cal Sub"]["minutes"] == 27
    assert change_by_name["Cal Sub"]["substitute_appearances"] == 1


def test_return_readiness_blocks_suspended_player(repo: Repository, setup: dict) -> None:
    from seasonline.welfare_adapters import season_return_readiness
    from tests.factories import make_suspension

    blocked_season = _locked_sheet_season(repo, setup)
    make_suspension(repo, blocked_season["starters"][0], matches_banned=3)
    blocked_board = season_return_readiness(
        repo, blocked_season["season_id"], as_of="2026-09-20")
    assert blocked_board["players"] == 2 and blocked_board["blocked"] == 1
    assert blocked_board["ready"] == 1
    blocked_lines = blocked_board["lines"]
    assert isinstance(blocked_lines, list)
    assert blocked_lines[0]["player"] == "Alex Star"
    assert blocked_lines[0]["blockers"] == ["suspension_active:3"]
    assert blocked_lines[0]["matches_remaining"] == 3


def test_youth_load_refuses_when_no_youth_players(repo: Repository, setup: dict) -> None:
    from seasonline.errors import InputError
    from seasonline.welfare_adapters import season_youth_load

    adult_season = _locked_sheet_season(repo, setup)
    with refused("squad_youth_none", InputError):
        season_youth_load(repo, adult_season["season_id"], as_of="2026-09-20",
                          youth_age=18)
