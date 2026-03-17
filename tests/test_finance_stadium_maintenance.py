"""Stadium maintenance cover against plan board."""

from seasonline.finance_stadium_maintenance import (
    MaintenancecoverRow,
    maintenancecover_board,
    maintenancecover_summary,
)
from tests.factories import board_refusals


def test_maintenancecover_rates_binding_and_summary() -> None:
    board = maintenancecover_board((
        MaintenancecoverRow("roof works", 900000, 810000),
        MaintenancecoverRow("pitch works", 600000, 480000),
        MaintenancecoverRow("systems works", 450000, 427500),
    ))
    assert [line.maintenancecover_line_rate_bp
            for line in board.maintenancecover_lines] == [9000, 8000, 9500]
    assert [line.maintenancecover_line_verdict
            for line in board.maintenancecover_lines] == [
        'maintenancecover_maintained',
        'maintenancecover_partial',
        'maintenancecover_maintained']
    assert board.maintenancecover_binding == "pitch works"
    assert board.maintenancecover_overall_bp == 8807
    assert board.maintenancecover_total_gap_cents == 232500
    summary = maintenancecover_summary(board)
    assert summary.maintenancecover_summary_verdict == "maintenancecover_summary_strong"
    assert summary.maintenancecover_summary_binding == "pitch works"
    assert summary.maintenancecover_summary_overall_bp == 8807


def test_maintenancecover_refusals() -> None:
    board_refusals("maintenancecover", maintenancecover_board, MaintenancecoverRow)
