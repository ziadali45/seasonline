"""Youth transport check completion by route board."""

from seasonline.safeguarding_transport_checks import (
    TransportcoverRow,
    transportcover_board,
    transportcover_summary,
)
from tests.factories import refusal_batch


def test_transportcover_rates_binding_and_summary() -> None:
    board = transportcover_board((
        TransportcoverRow("away routes", 60, 58),
        TransportcoverRow("tournament routes", 40, 36),
        TransportcoverRow("training routes", 80, 79),
    ))
    assert [line.transportcover_line_rate_bp
            for line in board.transportcover_lines] == [9666, 9000, 9875]
    assert [line.transportcover_line_verdict
            for line in board.transportcover_lines] == [
        'transportcover_checked',
        'transportcover_gaps',
        'transportcover_checked']
    assert board.transportcover_binding == "tournament routes"
    assert board.transportcover_overall_bp == 9611
    assert board.transportcover_total_failed == 7
    summary = transportcover_summary(board)
    assert summary.transportcover_summary_verdict == "transportcover_summary_strong"
    assert summary.transportcover_summary_binding == "tournament routes"
    assert summary.transportcover_summary_overall_bp == 9611


def test_transportcover_refusals() -> None:
    with refusal_batch("transportcover_refusals") as case:
        case("transportcover_no_rows", lambda: transportcover_board(()))
        case("transportcover_count_negative",
             lambda: transportcover_board((TransportcoverRow("probe", -1, 0),)))
        case("transportcover_floor_range",
             lambda: transportcover_board((TransportcoverRow("probe", 10, 5),),
                                    transportcover_floor_bp=10001))
