"""Calendar depth adapters over seeded fixtures."""

from seasonline.calendar_depth_adapters import (
    season_break_clashes,
    season_weekend_density,
)
from seasonline.repository import Repository
from tests.factories import board_lines, make_fixture, refused


def test_break_clashes_board(repo: Repository, setup: dict) -> None:
    season_id = int(setup["season"]["id"])
    make_fixture(repo, setup)  # 2026-09-05 Alpha v Beta
    board = season_break_clashes(
        repo, season_id, as_of="2026-09-01",
        break_starts_on="2026-09-07", break_ends_on="2026-09-15")
    assert board["fixtures"] == 1 and board["clean"] == 0
    assert board["in_shoulder"] == 1 and board["inside_break"] == 0
    lines = board_lines(board)
    assert lines[0]["fixture"] == "Alpha v Beta"
    assert lines[0]["kind"] == "release_shoulder"
    assert lines[0]["days_from_break"] == 2


def test_weekend_density_board(repo: Repository, setup: dict) -> None:
    season_id = int(setup["season"]["id"])
    make_fixture(repo, setup)
    board = season_weekend_density(
        repo, season_id, as_of="2026-09-01",
        break_starts_on="2026-09-07", break_ends_on="2026-09-15")
    assert board["rounds"] == 1
    assert board["verdict"] == "roomy"
    assert board["available_weekends"] == board["total_weekends"] - 1


def test_weekend_density_refuses_partial_span(
        repo: Repository, setup: dict) -> None:
    make_fixture(repo, setup)
    with refused("density_break_span_partial"):
        season_weekend_density(repo, int(setup["season"]["id"]),
                               as_of="2026-09-01",
                               break_starts_on="2026-09-07")
