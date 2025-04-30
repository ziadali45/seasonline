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


def test_black_lines_exact_zones() -> None:
    from datetime import date

    from seasonline.broadcast_boards import black_lines

    black_board = black_lines((media_row(1, media_kickoff_minutes=900),
                               media_row(2, media_kickoff_minutes=1110,
                                         media_home="Gamma", media_away="Delta"),
                               media_row(3, media_kickoff_minutes=1260,
                                         media_home="Epsilon", media_away="Zeta")),
                              blackout_on=date(2026, 9, 5),
                              blackout_start_minutes=1020,
                              blackout_end_minutes=1140, buffer_minutes=60)
    assert [(row.black_fixture_id, row.black_zone) for row in black_board] == [
        (2, "blackout"), (1, "buffer")]


def test_black_lines_refuses_bad_span() -> None:
    from datetime import date

    from seasonline.broadcast_boards import black_lines

    assert_refusals((("media_blackout_span",
                      lambda: black_lines((media_row(),),
                                          blackout_on=date(2026, 9, 5),
                                          blackout_start_minutes=1200,
                                          blackout_end_minutes=600)),
                     ("media_blackout_buffer",
                      lambda: black_lines((media_row(),),
                                          blackout_on=date(2026, 9, 5),
                                          buffer_minutes=721))), InputError)


def test_feat_lines_exact_readiness_and_score() -> None:
    from seasonline.broadcast_boards import feat_lines

    feat_board = feat_lines((media_row(1, media_kickoff_minutes=1080),
                             media_row(2, media_kickoff_minutes=1080,
                                       media_floodlights=False,
                                       media_home="Gamma", media_away="Delta"),
                             media_row(3, media_venue=None, media_capacity=None,
                                       media_home="Epsilon", media_away="Zeta")))
    assert feat_board[0].feat_fixture_id == 1
    assert feat_board[0].feat_stakes_points == 14
    assert feat_board[0].feat_score == 150
    assert feat_board[0].feat_verdict == "ready"
    feat_blocked = {row.feat_fixture_id: row.feat_blockers for row in feat_board[1:]}
    assert feat_blocked[2] == ("no_floodlights",)
    assert feat_blocked[3] == ("no_venue", "capacity_unknown")


def test_feat_lines_refuses_bad_capacity() -> None:
    from seasonline.broadcast_boards import feat_lines

    assert_refusals((("media_feat_capacity",
                      lambda: feat_lines((media_row(),), min_capacity=-1)),
                     ("media_feat_evening",
                      lambda: feat_lines((media_row(),), evening_minutes=1440))),
                    InputError)


def test_disp_lines_exact_knock_on() -> None:
    from datetime import date

    from seasonline.broadcast_boards import disp_lines

    disp_board = disp_lines((media_row(1, media_originally_on=date(2026, 9, 2)),
                             media_row(2, media_home="Gamma", media_away="Delta",
                                       media_kickoff_minutes=960),
                             media_row(3, media_home="Epsilon", media_away="Zeta",
                                       media_on=date(2026, 9, 12),
                                       media_originally_on=date(2026, 9, 5))))
    assert [row.disp_fixture_id for row in disp_board] == [1, 3]
    assert disp_board[0].disp_delay_days == 3 and disp_board[0].disp_knock_on == 1
    assert disp_board[0].disp_verdict == "clashing"
    assert disp_board[1].disp_weekday_changed is False
    assert disp_board[1].disp_verdict == "absorbed"


def test_disp_lines_refuses_bad_turnaround() -> None:
    from seasonline.broadcast_boards import disp_lines

    assert_refusals((("media_disp_turnaround",
                      lambda: disp_lines((media_row(),), turnaround_minutes=-1)),),
                    InputError)
