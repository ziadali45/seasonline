"""Safeguarding audit action closure by theme board."""

from seasonline.safeguarding_audit_actions import (
    AuditclosureRow,
    auditclosure_board,
    auditclosure_summary,
)
from tests.factories import board_refusals


def test_auditclosure_rates_binding_and_summary() -> None:
    board = auditclosure_board((
        AuditclosureRow("policy actions", 24, 22),
        AuditclosureRow("training actions", 18, 13),
        AuditclosureRow("reporting actions", 15, 14),
    ))
    assert [line.auditclosure_line_rate_bp
            for line in board.auditclosure_lines] == [9166, 7222, 9333]
    assert [line.auditclosure_line_verdict
            for line in board.auditclosure_lines] == [
        'auditclosure_closing',
        'auditclosure_dragging',
        'auditclosure_closing']
    assert board.auditclosure_binding == "training actions"
    assert board.auditclosure_overall_bp == 5833
    assert board.auditclosure_total_shortfall == 8
    summary = auditclosure_summary(board)
    assert summary.auditclosure_summary_verdict == "auditclosure_summary_watch"
    assert summary.auditclosure_summary_binding == "training actions"
    assert summary.auditclosure_summary_overall_bp == 5833


def test_auditclosure_refusals() -> None:
    board_refusals("auditclosure", auditclosure_board, AuditclosureRow)
