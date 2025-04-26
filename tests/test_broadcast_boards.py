"""Broadcast window boards over stored kickoffs."""

from seasonline.broadcast_boards import win_lines
from seasonline.errors import InputError
from tests.factories import assert_refusals
from tests.test_broadcast import media_row


def test_win_lines_exact_verdicts_and_blockers() -> None:
    win_board = win_lines((media_row(1, media_kickoff_minutes=540),
                           media_row(2, media_kickoff_minutes=900),
                           media_row(3, media_kickoff_minutes=1080),
                           media_row(4, media_kickoff_minutes=1230,
                                     media_home="Gamma", media_away="Delta")))
    assert [row.win_fixture_id for row in win_board] == [1, 4, 2, 3]
    assert win_board[0].win_blockers == ("kickoff_too_early",)
    assert win_board[1].win_blockers == ("finish_too_late",)
    assert win_board[1].win_ends_minutes == 1320
    assert [row.win_verdict for row in win_board] == [
        "breach", "breach", "off_prime", "compliant"]


def test_win_lines_refuses_inverted_window() -> None:
    assert_refusals((("media_win_span",
                      lambda: win_lines((media_row(),), earliest_minutes=1200,
                                        latest_minutes=600)),
                     ("media_prime_start",
                      lambda: win_lines((media_row(),), prime_start_minutes=300))),
                    InputError)
