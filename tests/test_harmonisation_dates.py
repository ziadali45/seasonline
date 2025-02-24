"""Harmonised date engines: free slots ranked by clearance."""

from datetime import date

from seasonline.harmonisation import DatedFixture
from seasonline.harmonisation_dates import free_date_lines
from tests.factories import assert_refusals


def _dates_fixture(fid: int, competition: str, on: date, home: str, away: str) -> DatedFixture:
    return DatedFixture(harm_fixture_id=fid, harm_competition=competition, harm_on=on,
                        harm_home_club=home, harm_away_club=away)


FREE_FIXTURES = (
    _dates_fixture(41, "Premier", date(2026, 9, 5), "Alpha", "Beta"),
    _dates_fixture(42, "Cup", date(2026, 9, 19), "Alpha", "Gamma"),
    _dates_fixture(43, "Premier", date(2026, 9, 12), "Beta", "Gamma"))


def test_free_dates_clear_every_competition_and_rest_rule() -> None:
    free_board = free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
                                 to_on=date(2026, 9, 19), min_rest_days=2, limit=5)
    assert [row.free_on for row in free_board] == [date(2026, 9, 8), date(2026, 9, 9),
        date(2026, 9, 15), date(2026, 9, 16)]
    assert all(row.free_clearance_days > 2 for row in free_board)
    assert all(row.free_on not in (date(2026, 9, 5), date(2026, 9, 12), date(2026, 9, 19))
               for row in free_board)
    free_alpha = free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
                                 to_on=date(2026, 9, 19), clubs=("Alpha",), min_rest_days=2)
    assert free_alpha[0].free_on == date(2026, 9, 12)
    assert free_alpha[0].free_clearance_days == 7 and free_alpha[0].free_verdict == "wide"
    assert free_alpha[0].free_weekday == "Saturday"
    assert free_alpha[0].free_nearest_on == date(2026, 9, 5)


def test_free_dates_empty_is_an_answer_and_bounds_refuse() -> None:
    free_none = free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 4),
                                to_on=date(2026, 9, 7), min_rest_days=2)
    assert free_none == ()
    assert_refusals((("harm_free_span", lambda: free_date_lines(
            FREE_FIXTURES, from_on=date(2026, 9, 7), to_on=date(2026, 9, 5))),
        ("harm_free_rest", lambda: free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
            to_on=date(2026, 9, 19), min_rest_days=15)),
        ("harm_free_limit", lambda: free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
            to_on=date(2026, 9, 19), limit=0)),
        ("harm_free_clubs", lambda: free_date_lines(FREE_FIXTURES, from_on=date(2026, 9, 5),
            to_on=date(2026, 9, 19), clubs=("Alpha", "Alpha"))),
        ("harm_free_club_unknown", lambda: free_date_lines(FREE_FIXTURES,
            from_on=date(2026, 9, 5), to_on=date(2026, 9, 19), clubs=("Delta",))),
    ))
