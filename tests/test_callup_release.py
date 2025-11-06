"""Call-up release compliance board."""

from datetime import date

from seasonline.callup_release import CallupFact, callup_board
from seasonline.errors import InputError
from tests.factories import refused

START, END = date(2026, 9, 7), date(2026, 9, 15)


def _call(pid: int, released: date | None, returned: date | None = None,
          fixtures: tuple[date, ...] = ()) -> CallupFact:
    return CallupFact(pid, f"Player {pid}", "Alpha", released, returned, fixtures)


def test_callup_verdicts_and_missed_fixtures() -> None:
    board = callup_board((
        _call(1, date(2026, 9, 4), date(2026, 9, 16),
              (date(2026, 9, 5), date(2026, 9, 19))),
        _call(2, date(2026, 9, 6)),
        _call(3, None),
        _call(4, date(2026, 9, 3), date(2026, 9, 18)),
    ), window_starts_on=START, window_ends_on=END)
    by_id = {line.call_line_player_id: line for line in board.call_board_lines}
    assert by_id[1].call_line_verdict == "compliant"
    assert by_id[1].call_line_release_due_on == date(2026, 9, 4)
    assert by_id[1].call_line_fixtures_missed == 1
    assert by_id[2].call_line_verdict == "late_release"
    assert by_id[2].call_line_release_late_days == 2
    assert by_id[3].call_line_verdict == "unreleased"
    assert by_id[4].call_line_verdict == "late_return"
    assert by_id[4].call_line_release_late_days == 2
    assert (board.call_board_compliant, board.call_board_late,
            board.call_board_unreleased) == (1, 2, 1)
    assert board.call_board_fixtures_missed == 1


def test_callup_refusals() -> None:
    with refused("callup_none", InputError):
        callup_board([], window_starts_on=START, window_ends_on=END)
    with refused("callup_window_inverted", InputError):
        callup_board([_call(1, START)], window_starts_on=END,
                     window_ends_on=START)
