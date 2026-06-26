"""Declared boards register themselves and run generically by prefix."""

import pytest

from seasonline import finals_accessible_seating  # noqa: F401  (declares accessfill)
from seasonline.errors import RefusalError
from seasonline.judged_board import registered_boards, run_board


def test_declared_board_registers_and_runs() -> None:
    assert "accessfill" in registered_boards()
    board = run_board("accessfill", (("North", 100, 90), ("South", 100, 50)))
    assert board.accessfill_overall_bp == 7000
    assert board.accessfill_binding == "North"
    assert board.accessfill_lines[0].accessfill_line_verdict == "accessfill_full"


def test_run_board_unknown_prefix_refuses() -> None:
    with pytest.raises(RefusalError) as caught:
        run_board("no_such_board", (("North", 1, 1),))
    assert caught.value.code == "board_unknown"


def test_run_board_floor_override() -> None:
    board = run_board("accessfill", (("North", 100, 90),), floor_bp=9500)
    assert board.accessfill_lines[0].accessfill_line_verdict == "accessfill_quiet"
