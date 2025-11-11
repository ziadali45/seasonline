"""Safeguarding lead cover board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.safeguarding_cover import CoverFixture, cover_board
from tests.factories import refused

DAY = date(2026, 9, 12)


def test_cover_uncovered_and_double_booked() -> None:
    board = cover_board((
        CoverFixture(1, "U12 Alpha v Beta", DAY, "Sam Lead"),
        CoverFixture(2, "U14 Gamma v Delta", DAY, "Sam Lead"),
        CoverFixture(3, "U16 Echo v Foxtrot", DAY, None),
        CoverFixture(4, "U12 Golf v Hotel", date(2026, 9, 19), "Sam Lead"),
    ))
    assert board.cover_uncovered == (3,)
    assert board.cover_double_booked == ("Sam Lead on 2026-09-12",)
    assert board.cover_leads_used == 1
    assert board.cover_verdict == "uncovered_fixtures"


def test_cover_covered_and_refusal() -> None:
    board = cover_board([CoverFixture(1, "U12 A v B", DAY, "Sam Lead")])
    assert board.cover_verdict == "covered"
    with refused("cover_no_fixtures", InputError):
        cover_board([])
