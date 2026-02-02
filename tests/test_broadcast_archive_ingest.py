"""Broadcast archive ingest completion by season board."""

from seasonline.broadcast_archive_ingest import (
    IngestrateRow,
    ingestrate_board,
    ingestrate_summary,
)
from tests.factories import refusal_batch


def test_ingestrate_rates_binding_and_summary() -> None:
    board = ingestrate_board((
        IngestrateRow("recent seasons", 400, 392),
        IngestrateRow("expansion seasons", 600, 510),
        IngestrateRow("founding seasons", 300, 210),
    ))
    assert [line.ingestrate_line_rate_bp
            for line in board.ingestrate_lines] == [9800, 8500, 7000]
    assert [line.ingestrate_line_verdict
            for line in board.ingestrate_lines] == [
        'ingestrate_archived',
        'ingestrate_backlogged',
        'ingestrate_backlogged']
    assert board.ingestrate_binding == "expansion seasons"
    assert board.ingestrate_overall_bp == 5250
    assert board.ingestrate_total_shortfall == 188
    summary = ingestrate_summary(board)
    assert summary.ingestrate_summary_verdict == "ingestrate_summary_watch"
    assert summary.ingestrate_summary_binding == "expansion seasons"
    assert summary.ingestrate_summary_overall_bp == 5250


def test_ingestrate_refusals() -> None:
    with refusal_batch("ingestrate_refusals") as case:
        case("ingestrate_no_rows", lambda: ingestrate_board(()))
        case("ingestrate_count_negative",
             lambda: ingestrate_board((IngestrateRow("probe", -1, 0),)))
        case("ingestrate_floor_range",
             lambda: ingestrate_board((IngestrateRow("probe", 10, 5),),
                                    ingestrate_floor_bp=10001))
