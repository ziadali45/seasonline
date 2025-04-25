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
