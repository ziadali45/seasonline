"""Media fixture windows over stored kickoff facts."""

from datetime import date

from seasonline.broadcast import MediaFixture, checked_media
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
