"""Energy cost against budget by site board."""

from seasonline.finance_energy_cost import (
    EnergycoverRow,
    energycover_board,
    energycover_summary,
)
from tests.factories import refusal_batch


def test_energycover_rates_binding_and_summary() -> None:
    board = energycover_board((
        EnergycoverRow("stadium", 700000, 630000),
        EnergycoverRow("training ground", 300000, 240000),
        EnergycoverRow("academy", 180000, 171000),
    ))
    assert [line.energycover_line_rate_bp
            for line in board.energycover_lines] == [9000, 8000, 9500]
    assert [line.energycover_line_verdict
            for line in board.energycover_lines] == [
        'energycover_within',
        'energycover_over',
        'energycover_within']
    assert board.energycover_binding == "stadium"
    assert board.energycover_overall_bp == 8822
    assert board.energycover_total_gap_cents == 139000
    summary = energycover_summary(board)
    assert summary.energycover_summary_verdict == "energycover_summary_watch"
    assert summary.energycover_summary_binding == "stadium"
    assert summary.energycover_summary_overall_bp == 8822


def test_energycover_refusals() -> None:
    with refusal_batch("energycover_refusals") as case:
        case("energycover_no_rows", lambda: energycover_board(()))
        case("energycover_count_negative",
             lambda: energycover_board((EnergycoverRow("probe", -1, 0),)))
        case("energycover_floor_range",
             lambda: energycover_board((EnergycoverRow("probe", 10, 5),),
                                    energycover_floor_bp=10001))
