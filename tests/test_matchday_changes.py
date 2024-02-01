"""Substitution verdicts: limits, windows, half-time and return rules."""

import pytest

from seasonline.matchday_changes import (
    ChangeState,
    SubstitutionLimits,
    apply_change,
    validate_change,
)
from tests.factories import assert_refusals

START = ChangeState(on_pitch=tuple(range(1, 12)), bench=(12, 13, 14, 15, 16))
LIMITS = SubstitutionLimits()


@pytest.mark.parametrize(("off", "on", "minute", "windows", "consumes"), [
    (9, 12, 60, (60,), True),
    (4, 13, 45, (), False),
    (7, 14, 1, (1,), True),
    (11, 16, 105, (105,), True),
])
def test_legal_change_windows(off, on, minute, windows, consumes) -> None:
    verdict = validate_change(START, off_id=off, on_id=on, minute=minute,
                              limits=LIMITS)
    assert (verdict.ok, verdict.windows_after, verdict.consumes_window) == (
        True, windows, consumes)
    assert verdict.substitutions_after == 1


def test_same_minute_changes_share_one_window() -> None:
    after_one = apply_change(START, off_id=9, on_id=12, minute=70,
                             limits=LIMITS)
    second = validate_change(after_one, off_id=10, on_id=13, minute=70,
                             limits=LIMITS)
    assert (second.ok, second.consumes_window, second.windows_after) == (
        True, False, (70,))
    assert 12 in after_one.on_pitch and 9 not in after_one.on_pitch
    assert after_one.bench == (13, 14, 15, 16)
    assert after_one.came_off == (9,) and after_one.came_on == (12,)


@pytest.mark.parametrize(("state", "off", "on", "minute", "blockers"), [
    (START, 9, 9, 60, ("same_player:9", "player_already_on_pitch:9")),
    (START, 99, 12, 60, ("player_not_on_pitch:99",)),
    (START, 9, 99, 60, ("player_not_on_bench:99",)),
    (START, 9, 12, 0, ("minute_out_of_range:0 not in 1..105",)),
    (START, 9, 12, 106, ("minute_out_of_range:106 not in 1..105",)),
    (ChangeState(START.on_pitch, START.bench, came_off=(12,)),
     9, 12, 60, ("return_not_allowed:12",)),
    (ChangeState(START.on_pitch, START.bench, substitutions_made=5),
     9, 12, 60, ("substitution_limit:5>=5",)),
    (ChangeState(START.on_pitch, START.bench,
                 window_minutes=(55, 65, 75), substitutions_made=3),
     9, 12, 80, ("window_limit:4>3",)),
])
def test_change_blockers_exact(state, off, on, minute, blockers) -> None:
    verdict = validate_change(state, off_id=off, on_id=on, minute=minute,
                              limits=LIMITS)
    assert (verdict.ok, verdict.blockers) == (False, blockers)


def test_rolling_substitutions_allow_return() -> None:
    rolling = SubstitutionLimits(max_substitutions=9, max_windows=9,
                                 match_minutes=80, rolling=True)
    state = ChangeState(on_pitch=(1, 2, 3), bench=(4,), came_off=(5,),
                        came_on=(4,), substitutions_made=1)
    assert validate_change(state, off_id=2, on_id=5, minute=79,
                           limits=rolling).ok is True


def test_apply_change_and_limits_refuse_typed() -> None:
    assert_refusals([
        ("change_not_legal", lambda: apply_change(
            START, off_id=9, on_id=99, minute=60, limits=LIMITS)),
        ("change_limits_invalid", lambda: validate_change(
            START, off_id=9, on_id=12, minute=60,
            limits=SubstitutionLimits(max_substitutions=-1))),
        ("change_limits_invalid", lambda: validate_change(
            START, off_id=9, on_id=12, minute=60,
            limits=SubstitutionLimits(match_minutes=5))),
    ])
