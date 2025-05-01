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
                      lambda: checked_media((media_row(media_match_minutes=5),)))),
                    InputError)

def test_slot_lines_group_overlapping_windows() -> None:
    slot_board = slot_lines((media_row(1), media_row(2, media_division="Cup",
        media_home="Gamma", media_away="Delta", media_kickoff_minutes=960),
        media_row(3, media_home="Epsilon", media_away="Zeta",
                  media_kickoff_minutes=1200)),
        turnaround_minutes=30)
    assert len(slot_board) == 1
    assert slot_board[0].slot_fixture_ids == (1, 2)
    assert slot_board[0].slot_divisions == ("Cup", "Premier")
    assert slot_board[0].slot_starts_minutes == 900
    assert slot_board[0].slot_ends_minutes == 1080
    assert slot_board[0].slot_overlap_minutes == 60
    assert slot_board[0].slot_verdict == "cross_division"


def test_slot_lines_refuses_bad_turnaround() -> None:
    assert_refusals((("media_turnaround",
                      lambda: slot_lines((media_row(),), turnaround_minutes=241)),),
                    InputError)


def test_slot_groups_never_double_count_fixtures() -> None:
    slot_rows = tuple(media_row(index + 1, media_home=f"Home{index}",
                                media_away=f"Away{index}",
                                media_kickoff_minutes=600 + index * 45)
                      for index in range(10))
    slot_board = slot_lines(slot_rows, turnaround_minutes=15)
    slot_seen = [fixture_id for row in slot_board for fixture_id in row.slot_fixture_ids]
    assert len(slot_seen) == len(set(slot_seen))
    assert all(row.slot_overlap_minutes >= 0 for row in slot_board)


def test_eve_and_bal_lines_exact() -> None:
    from seasonline.broadcast import bal_lines, eve_lines

    eve_board = eve_lines((media_row(1, media_kickoff_minutes=1080),
                           media_row(2, media_kickoff_minutes=1080,
                                     media_floodlights=False,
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

    assert_refusals((("media_eve_span",
                      lambda: eve_lines((media_row(),), evening_minutes=1400)),
                     ("media_bal_prime",
                      lambda: bal_lines((media_row(),), prime_start_minutes=1300,
                                        prime_end_minutes=1200))), InputError)
