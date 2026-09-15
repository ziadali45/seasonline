"""Incident reporting completeness by venue board."""

from seasonline.safeguarding_incident_reporting import (
    ReportcoverRow,
    reportcover_board,
    reportcover_summary,
)
from tests.factories import board_refusals


def test_reportcover_rates_binding_and_summary() -> None:
    board = reportcover_board((
        ReportcoverRow("main stadium", 90, 85),
        ReportcoverRow("training ground", 60, 48),
        ReportcoverRow("academy", 45, 43),
    ))
    assert [line.reportcover_line_rate_bp
            for line in board.reportcover_lines] == [9444, 8000, 9555]
    assert [line.reportcover_line_verdict
            for line in board.reportcover_lines] == [
        'reportcover_complete',
        'reportcover_partial',
        'reportcover_complete']
    assert board.reportcover_binding == "training ground"
    assert board.reportcover_overall_bp == 9025
    assert board.reportcover_total_failed == 19
    summary = reportcover_summary(board)
    assert summary.reportcover_summary_verdict == "reportcover_summary_strong"
    assert summary.reportcover_summary_binding == "training ground"
    assert summary.reportcover_summary_overall_bp == 9025


def test_reportcover_refusals() -> None:
    board_refusals("reportcover", reportcover_board, ReportcoverRow)
