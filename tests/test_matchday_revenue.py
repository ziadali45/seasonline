"""Matchday revenue mix board."""

from seasonline.matchday_revenue import RevenueStream, revenue_board
from tests.factories import refusal_batch


def test_revenue_mix_and_yield() -> None:
    board = revenue_board([
        RevenueStream("tickets", 6000000),
        RevenueStream("hospitality", 2500000),
        RevenueStream("concessions", 1500000),
    ], attendance=10000)
    assert board.revenue_total_cents == 10000000
    assert board.revenue_per_attendee_cents == 1000
    assert board.revenue_lines[0].revenue_line_stream == "tickets"
    assert board.revenue_lines[0].revenue_line_share_bp == 6000
    assert board.revenue_verdict == "balanced_mix"


def test_revenue_concentration_and_refusals() -> None:
    board = revenue_board([
        RevenueStream("tickets", 9000000),
        RevenueStream("concessions", 1000000),
    ], attendance=10000)
    assert board.revenue_lines[0].revenue_line_verdict == "concentrated"
    assert board.revenue_verdict == "concentrated_mix"
    with refusal_batch("revenue_concentration_and_refusals") as case:
        case("revenue_no_streams", lambda: revenue_board([], attendance=1))
        case("revenue_amount_negative",
         lambda: revenue_board([RevenueStream("tickets", -1)],
                               attendance=1))
