"""Season phase machine: order, translation, move classification."""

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
    ("play", "awards", "skip"), ("setup", "play", "skip"),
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
    assert life.allowed_targets("play") == ("playoffs",)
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
