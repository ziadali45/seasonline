"""Matchday operating cost against budget board."""

from seasonline.finance_matchday_cost import (
    MatchcostRow,
    matchcost_board,
    matchcost_summary,
)
from tests.factories import refusal_batch


def test_matchcost_rates_binding_and_summary() -> None:
    board = matchcost_board((
        MatchcostRow("stewarding", 600000, 570000),
        MatchcostRow("policing", 900000, 720000),
        MatchcostRow("cleaning", 200000, 190000),
    ))
    assert [line.matchcost_line_rate_bp
            for line in board.matchcost_lines] == [9500, 8000, 9500]
    assert [line.matchcost_line_verdict
            for line in board.matchcost_lines] == [
        'matchcost_within',
        'matchcost_over',
        'matchcost_within']
    assert board.matchcost_binding == "policing"
    assert board.matchcost_overall_bp == 8705
    assert board.matchcost_total_gap_cents == 220000
    summary = matchcost_summary(board)
    assert summary.matchcost_summary_verdict == "matchcost_summary_watch"
    assert summary.matchcost_summary_binding == "policing"
    assert summary.matchcost_summary_overall_bp == 8705


def test_matchcost_refusals() -> None:
    with refusal_batch("matchcost_refusals") as case:
        case("matchcost_no_rows", lambda: matchcost_board(()))
        case("matchcost_count_negative",
             lambda: matchcost_board((MatchcostRow("probe", -1, 0),)))
        case("matchcost_floor_range",
             lambda: matchcost_board((MatchcostRow("probe", 10, 5),),
                                    matchcost_floor_bp=10001))
