"""Sponsor yield against contracted value board."""

from seasonline.finance_sponsor_yield import (
    SponsoryieldRow,
    sponsoryield_board,
    sponsoryield_summary,
)
from tests.factories import refusal_batch


def test_sponsoryield_rates_binding_and_summary() -> None:
    board = sponsoryield_board((
        SponsoryieldRow("shirt sponsor", 5000000, 4600000),
        SponsoryieldRow("stadium sponsor", 3000000, 2100000),
        SponsoryieldRow("kit sponsor", 2000000, 1900000),
    ))
    assert [line.sponsoryield_line_rate_bp
            for line in board.sponsoryield_lines] == [9200, 7000, 9500]
    assert [line.sponsoryield_line_verdict
            for line in board.sponsoryield_lines] == [
        'sponsoryield_delivering',
        'sponsoryield_soft',
        'sponsoryield_delivering']
    assert board.sponsoryield_binding == "stadium sponsor"
    assert board.sponsoryield_overall_bp == 8600
    assert board.sponsoryield_total_gap_cents == 1400000
    summary = sponsoryield_summary(board)
    assert summary.sponsoryield_summary_verdict == "sponsoryield_summary_strong"
    assert summary.sponsoryield_summary_binding == "stadium sponsor"
    assert summary.sponsoryield_summary_overall_bp == 8600


def test_sponsoryield_refusals() -> None:
    with refusal_batch("sponsoryield_refusals") as case:
        case("sponsoryield_no_rows", lambda: sponsoryield_board(()))
        case("sponsoryield_count_negative",
             lambda: sponsoryield_board((SponsoryieldRow("probe", -1, 0),)))
        case("sponsoryield_floor_range",
             lambda: sponsoryield_board((SponsoryieldRow("probe", 10, 5),),
                                    sponsoryield_floor_bp=10001))
