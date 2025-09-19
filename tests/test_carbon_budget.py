"""Season carbon budget board."""

from seasonline.carbon_budget import CarbonSource, carbon_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_carbon_budget_per_source() -> None:
    board = carbon_board([
        CarbonSource("energy", 500000, 420000),
        CarbonSource("travel", 300000, 360000),
        CarbonSource("catering", 100000, 90000),
        CarbonSource("waste", 50000, 40000),
    ])
    by_source = {line.carbon_line_source: line
                 for line in board.carbon_lines}
    assert by_source["energy"].carbon_line_used_bp == 8400
    assert by_source["energy"].carbon_line_verdict == "within_budget"
    assert by_source["travel"].carbon_line_used_bp == 12000
    assert by_source["travel"].carbon_line_overrun_kg == 60000
    assert by_source["travel"].carbon_line_verdict == "over_budget"
    assert board.carbon_overrun_sources == 1
    assert board.carbon_total_budget_kg == 950000
    assert board.carbon_total_actual_kg == 910000
    assert board.carbon_verdict == "season_within_budget"
    assert board.carbon_lines[0].carbon_line_source == "travel"


def test_carbon_season_over_budget() -> None:
    board = carbon_board([CarbonSource("travel", 1000, 1500)])
    assert board.carbon_verdict == "season_over_budget"
    assert board.carbon_lines[0].carbon_line_overrun_kg == 500


def test_carbon_refusals() -> None:
    assert_refusals([
        ("carbon_no_sources", lambda: carbon_board([])),
        ("carbon_count_negative",
         lambda: carbon_board([CarbonSource("travel", -1, 0)])),
    ], InputError)
