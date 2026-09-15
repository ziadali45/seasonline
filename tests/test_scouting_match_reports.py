"""Scouting match report delivery against plan board."""

from seasonline.scouting_match_reports import (
    ScoutreportRow,
    scoutreport_board,
    scoutreport_summary,
)
from tests.factories import board_refusals


def test_scoutreport_rates_binding_and_summary() -> None:
    board = scoutreport_board((
        ScoutreportRow("north stand", 18, 15),
        ScoutreportRow("east stand", 10, 12),
        ScoutreportRow("south stand", 14, 14),
    ))
    assert [line.scoutreport_line_rate_bp
            for line in board.scoutreport_lines] == [8333, 12000, 10000]
    assert [line.scoutreport_line_verdict
            for line in board.scoutreport_lines] == [
        'scoutreport_missing',
        'scoutreport_partial',
        'scoutreport_filed']
    assert board.scoutreport_binding == "east stand"
    assert board.scoutreport_overall_bp == 9761
    assert board.scoutreport_total_variance == -1
    summary = scoutreport_summary(board)
    assert summary.scoutreport_summary_verdict == "scoutreport_summary_watch"
    assert summary.scoutreport_summary_binding == "east stand"
    assert summary.scoutreport_summary_overall_bp == 9761


def test_scoutreport_refusals() -> None:
    board_refusals("scoutreport", scoutreport_board, ScoutreportRow)
