"""Player load: ACWR bands, monotony, capped progression."""

import pytest

from seasonline.errors import RefusalError
from seasonline.player_load import (
    assess_load,
    progression_plan,
    squad_load_report,
    weekly_totals,
)

STEADY = tuple([100] * 28)


def test_steady_load_is_sweet_spot() -> None:
    outcome = assess_load(STEADY)
    assert outcome.acute == 700
    assert outcome.chronic_weekly == 700
    assert outcome.ratio_bp == 10_000
    assert outcome.band == "sweet_spot"
    assert outcome.monotony_bp == 0  # no variation in the acute week


def test_spike_is_danger_and_rest_is_under() -> None:
    spiked = tuple([100] * 21 + [300] * 7)
    assert assess_load(spiked).band == "danger"
    rested = tuple([100] * 21 + [10] * 7)
    assert assess_load(rested).band == "under"
    unbased = tuple([0] * 21 + [50] * 7)
    outcome = assess_load(unbased)
    assert outcome.band in ("danger", "unbased")


def test_weekly_totals_and_refusals() -> None:
    assert weekly_totals(tuple(range(1, 16))) == (28, 77)
    with pytest.raises(RefusalError) as caught:
        assess_load(tuple([100] * 27))
    assert caught.value.code == "load_series_short"
    with pytest.raises(RefusalError):
        assess_load(tuple([100] * 27 + [-1]))


def test_progression_plan_caps_increase() -> None:
    plan = progression_plan(1000, 1500, max_increase_bp=1000)
    assert plan[-1] == 1500
    assert all(later <= earlier * 11 // 10 + 1
               for earlier, later in zip((1000, *plan), plan, strict=False))
    assert progression_plan(1500, 1000) == (1000,)
    with pytest.raises(RefusalError) as caught:
        progression_plan(100, 10_000, max_weeks=4)
    assert caught.value.code == "load_progression_unreachable"


def test_squad_report_orders_by_risk() -> None:
    report = squad_load_report({
        1: STEADY,
        2: tuple([100] * 21 + [300] * 7),
        3: tuple([100] * 21 + [10] * 7),
    })
    assert [player for player, _row in report] == [2, 3, 1]
    with pytest.raises(RefusalError):
        squad_load_report({})
