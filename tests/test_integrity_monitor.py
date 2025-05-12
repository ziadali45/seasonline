"""Integrity result facts: validation refuses impossible scorelines."""

from datetime import date

from seasonline.errors import InputError
from seasonline.integrity_monitor import ResultFact, checked_results
from tests.factories import assert_refusals


def result_row(fixture_id: int = 1, **overrides: object) -> ResultFact:
    """One played Premier fixture, Alpha beat Beta 2-1 from 1-0."""
    result_base = ResultFact(res_fixture_id=fixture_id, res_division="Premier",
        res_home="Alpha", res_away="Beta", res_on=date(2026, 9, 5),
        res_status="played", res_home_score=2, res_away_score=1,
        res_home_half=1, res_away_half=0, res_late_home_goals=1,
        res_result_status="verified")
    return result_base._replace(**overrides)


def test_checked_results_sorts_by_date_then_id() -> None:
    watch_later = result_row(2, res_on=date(2026, 9, 12))
    watch_earlier = result_row(3)
    assert [row.res_fixture_id for row in checked_results(
        (watch_later, watch_earlier))] == [3, 2]


def test_checked_results_refuses_malformed_facts() -> None:
    assert_refusals((
        ("watch_results_empty", lambda: checked_results(())),
        ("watch_fixture_id", lambda: checked_results((result_row(0),))),
        ("watch_fixture_duplicate",
         lambda: checked_results((result_row(1), result_row(1)))),
        ("watch_names_blank", lambda: checked_results((result_row(res_home=" "),))),
        ("watch_club_self", lambda: checked_results((result_row(res_away="Alpha"),))),
        ("watch_score_partial",
         lambda: checked_results((result_row(res_away_score=None),))),
        ("watch_score_negative",
         lambda: checked_results((result_row(res_home_score=-1),))),
        ("watch_half_above_final",
         lambda: checked_results((result_row(res_home_half=3),))),
        ("watch_late_goals",
         lambda: checked_results((result_row(res_late_home_goals=3),))),
    ), InputError)


def test_checked_results_keeps_missing_half_visible() -> None:
    watch_unmeasured = result_row(res_home_half=None, res_away_half=None)
    watch_checked = checked_results((watch_unmeasured,))
    assert watch_checked[0].res_home_half is None
    assert watch_checked[0].res_home_score == 2
