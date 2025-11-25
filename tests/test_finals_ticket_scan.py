"""Finals ticket scan success by checkpoint board."""

from seasonline.finals_ticket_scan import ScanrateRow, scanrate_board, scanrate_summary
from tests.factories import refusal_batch


def test_scanrate_rates_binding_and_summary() -> None:
    board = scanrate_board((
        ScanrateRow("turnstile bank", 5000, 4900),
        ScanrateRow("hospitality desk", 800, 720),
        ScanrateRow("media entrance", 400, 396),
    ))
    assert [line.scanrate_line_rate_bp for line in board.scanrate_lines] == [9800, 9000, 9900]
    assert [line.scanrate_line_verdict
            for line in board.scanrate_lines] == [
        'scanrate_sealed',
        'scanrate_leaking',
        'scanrate_sealed']
    assert board.scanrate_binding == "turnstile bank"
    assert board.scanrate_overall_bp == 9703
    assert board.scanrate_total_failed == 184
    summary = scanrate_summary(board)
    assert summary.scanrate_summary_verdict == "scanrate_summary_strong"
    assert summary.scanrate_summary_binding == "turnstile bank"
    assert summary.scanrate_summary_overall_bp == 9703


def test_scanrate_refusals() -> None:
    with refusal_batch("scanrate_refusals") as case:
        case("scanrate_no_rows", lambda: scanrate_board(()))
        case("scanrate_count_negative",
             lambda: scanrate_board((ScanrateRow("probe", -1, 0),)))
        case("scanrate_floor_range",
             lambda: scanrate_board((ScanrateRow("probe", 10, 5),),
                                    scanrate_floor_bp=10001))
