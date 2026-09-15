"""Finals steward post fill by sector board."""

from seasonline.finals_steward_posts import PostfillRow, postfill_board, postfill_summary
from tests.factories import board_refusals


def test_postfill_rates_binding_and_summary() -> None:
    board = postfill_board((
        PostfillRow("north stand", 60, 58),
        PostfillRow("south stand", 55, 44),
        PostfillRow("pitch perimeter", 40, 40),
    ))
    assert [line.postfill_line_rate_bp for line in board.postfill_lines] == [9666, 8000, 10000]
    assert [line.postfill_line_verdict
            for line in board.postfill_lines] == [
        'postfill_covered',
        'postfill_thin',
        'postfill_covered']
    assert board.postfill_binding == "pitch perimeter"
    assert board.postfill_overall_bp == 9161
    assert board.postfill_total_spare == 13
    summary = postfill_summary(board)
    assert summary.postfill_summary_verdict == "postfill_summary_strong"
    assert summary.postfill_summary_binding == "pitch perimeter"
    assert summary.postfill_summary_overall_bp == 9161


def test_postfill_refusals() -> None:
    board_refusals("postfill", postfill_board, PostfillRow)
