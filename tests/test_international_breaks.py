"""International break clash board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.international_breaks import (
    BreakFact,
    BreakFixture,
    break_board,
    release_span,
)
from tests.factories import refused

WINDOWS = (BreakFact("September", date(2026, 9, 7), date(2026, 9, 15)),
           BreakFact("October", date(2026, 10, 5), date(2026, 10, 13)))


def _fixture(fid: int, on: date) -> BreakFixture:
    return BreakFixture(fid, on, f"Match {fid}")


def test_break_clashes_kinds_and_counts() -> None:
    board = break_board([
        _fixture(1, date(2026, 9, 5)),    # release shoulder, 2 days out
        _fixture(2, date(2026, 9, 10)),   # inside
        _fixture(3, date(2026, 9, 16)),   # return shoulder, 1 day out
        _fixture(4, date(2026, 9, 20)),   # clean
        _fixture(5, date(2026, 10, 13)),  # inside October
    ], WINDOWS, release_days=2, return_days=1)
    kinds = {clash.clash_fixture_id: clash.clash_kind
             for clash in board.break_board_clashes}
    assert kinds == {1: "release_shoulder", 2: "inside_break",
                     3: "return_shoulder", 5: "inside_break"}
    assert board.break_board_clean == 1 and board.break_board_fixtures == 5
    assert board.break_board_inside_break == 2 and board.break_board_in_shoulder == 2
    first = board.break_board_clashes[0]
    assert first.clash_days_from_break == 2
    assert first.clash_break_name == "September"


def test_release_span_exact() -> None:
    assert release_span(WINDOWS[0], release_days=2, return_days=1) == (
        date(2026, 9, 5), date(2026, 9, 16))


def test_break_refusals() -> None:
    with refused("break_no_windows", InputError):
        break_board([], (), release_days=2, return_days=1)
    with refused("break_windows_overlap", InputError):
        break_board([], (WINDOWS[0],
                         BreakFact("Clash", date(2026, 9, 16),
                                   date(2026, 9, 20))),
                    release_days=2, return_days=1)
    with refused("break_window_inverted", InputError):
        release_span(BreakFact("Bad", date(2026, 9, 15), date(2026, 9, 7)),
                     release_days=0, return_days=0)
    with refused("break_shoulder_negative", InputError):
        release_span(WINDOWS[0], release_days=-1, return_days=0)
