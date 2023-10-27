"""Season phase machine: order, translation, move classification."""

from datetime import date

import pytest

from seasonline import season_lifecycle as life
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_phase_order_is_the_season_story() -> None:
    assert life.PHASES == ("setup", "registration", "fixtures", "play",
                           "playoffs", "awards", "complete", "archive")
    assert [life.next_phase(phase) for phase in life.PHASES] == [
        "registration", "fixtures", "play", "playoffs", "awards",
        "complete", "archive", None]


@pytest.mark.parametrize(("phase", "status"), [
    ("setup", "draft"), ("registration", "registration"),
    ("fixtures", "fixtures"), ("play", "active"), ("playoffs", "playoffs"),
    ("awards", "awards"), ("complete", "complete"), ("archive", "archived"),
])
def test_phase_status_translation_round_trips(phase: str, status: str) -> None:
    assert life.status_of_phase(phase) == status
    assert life.phase_of_status(status) == phase


@pytest.mark.parametrize(("current", "target", "kind"), [
    ("setup", "registration", "advance"), ("fixtures", "play", "advance"),
    ("play", "awards", "advance"), ("setup", "play", "skip"),
    ("play", "fixtures", "regress"), ("archive", "setup", "regress"),
    ("awards", "awards", "same"), ("setup", "archive", "early-archive"),
    ("registration", "archive", "early-archive"),
    ("fixtures", "archive", "skip"), ("complete", "archive", "advance"),
])
def test_move_classification_table(current: str, target: str, kind: str) -> None:
    assert life.classify_move(current, target) == kind


def test_allowed_targets_include_early_archive_only_early() -> None:
    assert life.allowed_targets("setup") == ("registration", "archive")
    assert life.allowed_targets("registration") == ("fixtures", "archive")
    assert life.allowed_targets("play") == ("playoffs", "awards")
    assert life.allowed_targets("archive") == ()


def test_unknown_phase_and_status_refuse_with_codes() -> None:
    assert_refusals([
        ("season_phase_unknown", lambda: life.phase_index("pre-season")),
        ("season_phase_unknown", lambda: life.status_of_phase("")),
        ("season_status_unknown", lambda: life.phase_of_status("live")),
        ("season_phase_unknown", lambda: life.classify_move("play", "finals")),
    ], InputError)


def test_phase_comparisons_follow_lifecycle_order() -> None:
    assert life.phase_at_least("play", "fixtures")
    assert life.phase_at_least("awards", "awards")
    assert not life.phase_at_least("setup", "registration")
    assert life.phase_before("registration", "play")
    assert not life.phase_before("archive", "archive")


DATES = life.SeasonDates(date(2026, 9, 5), date(2027, 5, 29),
                         date(2026, 7, 1), date(2026, 8, 31))
READY = life.SeasonFacts(divisions=2, fixtures_total=12, played_fixtures=12,
                         brackets_total=1)


@pytest.mark.parametrize(("target", "facts", "as_of", "expected"), [
    ("registration", READY, date(2026, 7, 1), ()),
    ("registration", life.SeasonFacts(), date(2026, 7, 1), ("no_divisions",)),
    ("registration", READY, date(2026, 9, 1),
     ("registration_already_closed:2026-08-31",)),
    ("fixtures", life.SeasonFacts(divisions=1, short_divisions=1,
                                  pending_registrations=3), date(2026, 8, 20),
     ("divisions_short_of_teams:1", "pending_registrations:3")),
    ("play", life.SeasonFacts(divisions=2), date(2026, 9, 5),
     ("no_fixtures_published",)),
    ("play", life.SeasonFacts(fixtures_total=4, divisions_without_fixtures=1,
                              fixtures_without_venue=2), date(2026, 9, 1),
     ("divisions_without_fixtures:1", "fixtures_without_venue:2",
      "season_not_started:2026-09-05")),
    ("playoffs", life.SeasonFacts(unsettled_fixtures=2, played_fixtures=9),
     date(2027, 5, 1), ("unsettled_fixtures:2", "no_bracket_declared")),
    ("awards", life.SeasonFacts(brackets_open=1), date(2027, 5, 20),
     ("open_brackets:1",)),
    ("complete", life.SeasonFacts(awards_open=2, open_cases=1),
     date(2027, 5, 25), ("undecided_awards:2", "open_discipline_cases:1")),
    ("archive", life.SeasonFacts(open_cases=1, open_balance_cents=4500,
                                 active_suspensions=2), date(2027, 6, 1),
     ("open_discipline_cases:1", "unsettled_fees_cents:4500",
      "active_suspensions:2")),
    ("archive", READY, date(2027, 6, 1), ()),
])
def test_guard_blockers_table(target: str, facts: life.SeasonFacts,
                              as_of: date, expected: tuple[str, ...]) -> None:
    assert life.blockers_for(target, facts, DATES, as_of) == expected


def test_inverted_registration_window_blocks_opening() -> None:
    inverted = life.SeasonDates(date(2026, 9, 5), date(2027, 5, 29),
                                date(2026, 8, 31), date(2026, 7, 1))
    found = life.blockers_for("registration", READY, inverted, date(2026, 7, 15))
    assert found == ("registration_window_inverted",
                     "registration_already_closed:2026-07-01")


def _dates() -> life.SeasonDates:
    return life.SeasonDates(
        starts_on=date(2026, 9, 5), ends_on=date(2027, 5, 31),
        registration_opens_on=date(2026, 7, 1),
        registration_closes_on=date(2026, 8, 31))


@pytest.mark.parametrize(("target", "facts", "as_of", "expected"), [
    ("registration", life.SeasonFacts(divisions=1), date(2026, 7, 15), ()),
    ("registration", life.SeasonFacts(), date(2026, 9, 15),
     ("registration_already_closed:2026-08-31", "no_divisions")),
    ("fixtures", life.SeasonFacts(divisions=2, short_divisions=1,
                                  pending_registrations=3), date(2026, 8, 31),
     ("divisions_short_of_teams:1", "pending_registrations:3")),
    ("play", life.SeasonFacts(divisions=1, fixtures_total=6,
                              fixtures_without_venue=2), date(2026, 9, 1),
     ("fixtures_without_venue:2", "season_not_started:2026-09-05")),
    ("play", life.SeasonFacts(divisions=1, fixtures_total=6),
     date(2026, 9, 5), ()),
    ("awards", life.SeasonFacts(brackets_open=1), date(2027, 5, 1),
     ("open_brackets:1",)),
    ("complete", life.SeasonFacts(awards_open=2, open_cases=1),
     date(2027, 5, 20), ("undecided_awards:2", "open_discipline_cases:1")),
    ("archive", life.SeasonFacts(open_balance_cents=12500,
                                 active_suspensions=1), date(2027, 6, 1),
     ("unsettled_fees_cents:12500", "active_suspensions:1")),
    ("archive", life.SeasonFacts(), date(2027, 6, 1), ()),
    ("setup", life.SeasonFacts(), date(2026, 7, 1), ()),
])
def test_blockers_for_each_target(target: str, facts: life.SeasonFacts,
                                  as_of: date, expected: tuple) -> None:
    assert life.blockers_for(target, facts, _dates(), as_of) == expected


def test_registration_window_inverted_blocker() -> None:
    inverted = life.SeasonDates(
        starts_on=date(2026, 9, 5), ends_on=date(2027, 5, 31),
        registration_opens_on=date(2026, 8, 31),
        registration_closes_on=date(2026, 7, 1))
    blockers = life.blockers_for(
        "registration", life.SeasonFacts(divisions=1), inverted,
        date(2026, 7, 15))
    assert blockers == ("registration_window_inverted",
                        "registration_already_closed:2026-07-01")
