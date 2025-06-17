"""Media fixture windows over stored kickoff facts."""

from datetime import date

from seasonline.broadcast import MediaFixture, checked_media, slot_lines
from seasonline.errors import InputError
from tests.factories import assert_refusals


def media_row(fixture_id: int = 1, **overrides: object) -> MediaFixture:
    """One scheduled Premier fixture, 15:00 at a floodlit ground."""
    media_base = MediaFixture(media_fixture_id=fixture_id, media_division="Premier",
        media_tier=1, media_home="Alpha", media_away="Beta",
        media_on=date(2026, 9, 5), media_kickoff_minutes=900,
        media_match_minutes=90, media_status="scheduled", media_round=3,
        media_venue="North Ground", media_capacity=1000, media_floodlights=True,
        media_venue_status="active", media_home_points=7, media_away_points=4)
    return media_base._replace(**overrides)


def test_checked_media_refuses_malformed_facts() -> None:
    assert_refusals((("media_fixtures_empty", lambda: checked_media(())),
                     ("media_fixture_duplicate",
                      lambda: checked_media((media_row(1), media_row(1)))),
                     ("media_kickoff",
                      lambda: checked_media((media_row(media_kickoff_minutes=1440),))),
                     ("media_match_minutes",
                      lambda: checked_media((media_row(media_match_minutes=5),)))), InputError)

def test_slot_lines_group_overlapping_windows() -> None:
    slot_board = slot_lines((media_row(1), media_row(2, media_division="Cup",
        media_home="Gamma", media_away="Delta", media_kickoff_minutes=960),
        media_row(3, media_home="Epsilon", media_away="Zeta",
                  media_kickoff_minutes=1200)), turnaround_minutes=30)
    assert len(slot_board) == 1 and slot_board[0].slot_fixture_ids == (1, 2)
    assert slot_board[0].slot_divisions == ("Cup", "Premier")
    assert slot_board[0].slot_starts_minutes == 900 and slot_board[0].slot_ends_minutes == 1080
    assert slot_board[0].slot_overlap_minutes == 60
    assert slot_board[0].slot_verdict == "cross_division"


def test_slot_lines_refuses_bad_turnaround() -> None:
    assert_refusals((("media_turnaround",
                      lambda: slot_lines((media_row(),), turnaround_minutes=241)),), InputError)


def test_slot_groups_never_double_count_fixtures() -> None:
    slot_rows = tuple(media_row(index + 1, media_home=f"Home{index}", media_away=f"Away{index}",
                                media_kickoff_minutes=600 + index * 45)
                      for index in range(10))
    slot_board = slot_lines(slot_rows, turnaround_minutes=15)
    slot_seen = [fixture_id for row in slot_board for fixture_id in row.slot_fixture_ids]
    assert len(slot_seen) == len(set(slot_seen))
    assert all(row.slot_overlap_minutes >= 0 for row in slot_board)


def test_eve_and_bal_lines_exact() -> None:
    from seasonline.broadcast import bal_lines, eve_lines

    eve_board = eve_lines((media_row(1, media_kickoff_minutes=1080),
                           media_row(2, media_kickoff_minutes=1080, media_floodlights=False,
                                     media_home="Gamma", media_away="Delta"),
                           media_row(3, media_kickoff_minutes=900)))
    assert [row.eve_fixture_id for row in eve_board] == [2, 1]
    assert eve_board[0].eve_blockers == ("no_floodlights",)
    assert eve_board[1].eve_verdict == "lit" and eve_board[1].eve_ends_minutes == 1170
    bal_board = bal_lines((media_row(1, media_kickoff_minutes=1080),
                           media_row(2, media_kickoff_minutes=900,
                                     media_home="Gamma", media_away="Delta")))
    bal_alpha = next(row for row in bal_board if row.bal_club == "Alpha")
    assert bal_alpha.bal_prime_share_basis_points == 10000
    assert bal_alpha.bal_verdict == "prime_heavy"
    bal_gamma = next(row for row in bal_board if row.bal_club == "Gamma")
    assert bal_gamma.bal_verdict == "prime_starved" and bal_gamma.bal_daytime == 1


def test_eve_and_bal_refuse_bad_windows() -> None:
    from seasonline.broadcast import bal_lines, eve_lines

    assert_refusals((("media_eve_span", lambda: eve_lines((media_row(),), evening_minutes=1400)),
                     ("media_bal_prime", lambda: bal_lines((media_row(),), prime_start_minutes=1300,
                                        prime_end_minutes=1200))), InputError)


def test_slot_same_division_and_touching_windows() -> None:
    slot_touching = slot_lines((media_row(1, media_kickoff_minutes=600),
                                media_row(2, media_home="Xi", media_away="Omicron",
                                          media_kickoff_minutes=720)), turnaround_minutes=30)
    assert slot_touching == ()
    slot_same = slot_lines((media_row(1, media_kickoff_minutes=600),
                            media_row(2, media_home="Xi", media_away="Omicron",
                                      media_kickoff_minutes=660)), turnaround_minutes=30)
    assert slot_same[0].slot_verdict == "same_slot" and slot_same[0].slot_overlap_minutes == 60


def test_eve_blocker_combinations() -> None:
    from seasonline.broadcast import eve_lines

    eve_board = eve_lines((media_row(1, media_kickoff_minutes=1320, media_floodlights=False),
                           media_row(2, media_kickoff_minutes=1080,
                                     media_venue_status="maintenance",
                                     media_home="Iota", media_away="Kappa"),
                           media_row(3, media_kickoff_minutes=1080,
                                     media_venue=None, media_capacity=None,
                                     media_home="Epsilon", media_away="Zeta")))
    eve_by_id = {row.eve_fixture_id: row.eve_blockers for row in eve_board}
    assert eve_by_id[1] == ("no_floodlights", "finish_too_late")
    assert eve_by_id[2] == ("venue_not_active",) and eve_by_id[3] == ("no_venue",)
    assert all(row.eve_verdict == "blocked" for row in eve_board)


def test_bal_evening_and_daytime_buckets() -> None:
    from seasonline.broadcast import bal_lines

    bal_rows = (media_row(1, media_kickoff_minutes=600), media_row(2, media_kickoff_minutes=1080),
                media_row(3, media_kickoff_minutes=1260))
    bal_board = bal_lines(bal_rows)
    bal_buckets = next(row for row in bal_board if row.bal_club == "Alpha")
    assert (bal_buckets.bal_daytime, bal_buckets.bal_prime, bal_buckets.bal_evening) == (1, 1, 1)
    assert bal_buckets.bal_prime_share_basis_points == 3333
    assert bal_buckets.bal_verdict == "balanced"


def test_win_verdict_table() -> None:
    from seasonline.broadcast_boards import win_lines

    win_cases = ((599, 1, "breach"), (600, 1, "off_prime"), (1019, 1, "off_prime"),
                 (1020, 1, "compliant"), (1170, 1, "compliant"),
                 (1171, 1, "breach"), (600, 2, "compliant"), (900, 3, "compliant"))
    for win_index, (win_kickoff, win_tier, win_verdict) in enumerate(win_cases):
        win_board = win_lines((media_row(win_index + 1, media_kickoff_minutes=win_kickoff,
                                         media_tier=win_tier),))
        assert win_board[0].win_verdict == win_verdict, (win_kickoff, win_tier)
        assert win_board[0].win_ends_minutes == win_kickoff + 90


def test_black_zone_table() -> None:
    from datetime import date

    from seasonline.broadcast_boards import black_lines

    black_cases = ((900, "buffer"), (930, "buffer"), (931, "blackout"),
                   (1110, "blackout"), (1140, "buffer"), (1199, "buffer"),
                   (1200, ""), (600, ""))
    for black_index, (black_kickoff, black_zone) in enumerate(black_cases):
        black_board = black_lines(
            (media_row(black_index + 1, media_kickoff_minutes=black_kickoff),),
            blackout_on=date(2026, 9, 5), blackout_start_minutes=1020,
            blackout_end_minutes=1140, buffer_minutes=60)
        black_actual = black_board[0].black_zone if black_board else ""
        assert black_actual == black_zone, black_kickoff


def test_feat_blocker_table() -> None:
    from seasonline.broadcast_boards import feat_lines

    feat_cases = (({}, ()), ({"media_capacity": 499}, ("capacity_below_minimum",)),
                  ({"media_capacity": 500}, ()),
                  ({"media_venue_status": "closed"}, ("venue_not_active",)),
                  ({"media_kickoff_minutes": 1080, "media_floodlights": False},
                   ("no_floodlights",)),
                  ({"media_kickoff_minutes": 900, "media_floodlights": False}, ()))
    for feat_index, (feat_overrides, feat_blockers) in enumerate(feat_cases):
        feat_board = feat_lines((media_row(feat_index + 1, **feat_overrides),))
        assert feat_board[0].feat_blockers == feat_blockers, feat_overrides


def test_disp_delay_table() -> None:
    from datetime import date, timedelta

    from seasonline.broadcast_boards import disp_lines

    disp_cases = ((1, True), (7, False), (-2, True), (14, False), (3, True))
    for disp_index, (disp_delay, disp_weekday) in enumerate(disp_cases):
        disp_original = date(2026, 9, 5)
        disp_board = disp_lines((media_row(
            disp_index + 1, media_on=disp_original + timedelta(days=disp_delay),
            media_originally_on=disp_original),))
        assert disp_board[0].disp_delay_days == disp_delay, disp_delay
        assert disp_board[0].disp_weekday_changed is disp_weekday, disp_delay


def test_bal_prime_window_table() -> None:
    from seasonline.broadcast import bal_lines

    bal_window_cases = ((600, 900, 0), (900, 1080, 0), (1080, 1200, 10000),
                        (1020, 1081, 10000), (1081, 1260, 0), (0, 1440, 10000))
    for bal_start, bal_end, bal_share in bal_window_cases:
        bal_board = bal_lines((media_row(media_kickoff_minutes=1080),),
                              prime_start_minutes=bal_start,
                              prime_end_minutes=bal_end)
        bal_alpha_row = next(row for row in bal_board if row.bal_club == "Alpha")
        assert bal_alpha_row.bal_prime_share_basis_points == bal_share, bal_start


def test_eve_evening_threshold_table() -> None:
    from seasonline.broadcast import eve_lines

    eve_cases = ((900, 0), (1019, 0), (1020, 1), (1080, 1), (1260, 1))
    for eve_kickoff, eve_count in eve_cases:
        eve_board = eve_lines((media_row(media_kickoff_minutes=eve_kickoff),),
                              evening_minutes=1020)
        assert len(eve_board) == eve_count, eve_kickoff


def test_slot_turnaround_table() -> None:
    slot_cases = ((0, 0), (30, 0), (31, 1), (60, 1), (240, 1))
    for slot_turnaround, slot_count in slot_cases:
        slot_board = slot_lines((media_row(1, media_kickoff_minutes=600),
                                 media_row(2, media_home="Mu", media_away="Nu",
                                           media_kickoff_minutes=720)),
                                turnaround_minutes=slot_turnaround)
        assert len(slot_board) == slot_count, slot_turnaround
