"""Transfer valuation: age curve, contract, performance, injury."""

import pytest

from seasonline.errors import RefusalError
from seasonline.transfer_valuation import (
    age_factor_bp,
    contract_factor_bp,
    injury_factor_bp,
    performance_factor_bp,
    projected_value,
    value_player,
    value_range,
)


def test_age_factor_peak_rise_and_decline() -> None:
    assert age_factor_bp(27) == 10_000
    assert age_factor_bp(26) == 9_200
    assert age_factor_bp(25) == 8_464
    assert age_factor_bp(28) == 8_800
    assert age_factor_bp(29) == 7_744
    assert age_factor_bp(30, peak_age=30) == 10_000
    assert age_factor_bp(40) > 0
    assert age_factor_bp(20, rise_bp_per_year=0) == 10_000


def test_contract_factor_linear_to_full() -> None:
    assert contract_factor_bp(36) == 10_000
    assert contract_factor_bp(48) == 10_000
    assert contract_factor_bp(18) == 5_000
    assert contract_factor_bp(12) == 3_333
    assert contract_factor_bp(0) == 0
    assert contract_factor_bp(6, full_months=24) == 2_500


def test_performance_and_injury_factors() -> None:
    assert performance_factor_bp(10_000) == 10_000
    assert performance_factor_bp(12_500) == 12_500
    assert injury_factor_bp(0) == 10_000
    assert injury_factor_bp(730) == 6_000
    assert injury_factor_bp(365) == 8_000
    assert injury_factor_bp(73) == 9_600
    assert injury_factor_bp(100, window_days=100,
                            max_discount_bp=0) == 10_000


@pytest.mark.parametrize("call,code", [
    (lambda: age_factor_bp(14), "transfer_age"),
    (lambda: age_factor_bp(27, peak_age=19), "transfer_peak_age"),
    (lambda: age_factor_bp(27, decline_bp_per_year=5_001),
     "transfer_decline"),
    (lambda: contract_factor_bp(-1), "transfer_contract_months"),
    (lambda: contract_factor_bp(12, full_months=0),
     "transfer_full_months"),
    (lambda: performance_factor_bp(15_001), "transfer_performance"),
    (lambda: performance_factor_bp(10_000, floor_bp=10_001),
     "transfer_performance_rails"),
    (lambda: injury_factor_bp(731), "transfer_injury_days"),
    (lambda: injury_factor_bp(1, max_discount_bp=9_001),
     "transfer_injury_discount"),
])
def test_factor_refusals(call: object, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == code


PLAYER = {"age_years": 27, "contract_months": 36,
          "performance_bp": 10_000, "injury_days": 0}


def test_value_player_neutral_and_factored() -> None:
    neutral = value_player(1_000_000, **PLAYER)
    assert neutral.value_cents == 1_000_000
    assert neutral.age_bp == neutral.contract_bp == 10_000
    veteran = value_player(1_000_000, **{**PLAYER, "age_years": 29,
                                         "contract_months": 18})
    assert veteran.age_bp == 7_744 and veteran.contract_bp == 5_000
    assert veteran.value_cents == 387_200
    star = value_player(1_000_000, **{**PLAYER, "performance_bp": 12_000,
                                      "injury_days": 365})
    assert star.value_cents == 960_000
    free = value_player(1_000_000, **{**PLAYER, "contract_months": 0})
    assert free.value_cents == 0


def test_projected_value_and_range() -> None:
    now = projected_value(1_000_000, months_ahead=0, **PLAYER)
    assert now.value_cents == 1_000_000
    later = projected_value(1_000_000, months_ahead=12, **PLAYER)
    assert later.age_bp == 8_800 and later.contract_bp == 6_666
    assert later.value_cents == 586_608
    expired = projected_value(1_000_000, months_ahead=36, **PLAYER)
    assert expired.value_cents == 0
    assert value_range(1_000_000, **PLAYER) == (850_000, 1_000_000, 1_150_000)
    assert value_range(1_000_000, spread_bp=0, **PLAYER) == (1_000_000,) * 3


@pytest.mark.parametrize("call,code", [
    (lambda: value_player(0, **PLAYER),
     "transfer_base_value"),
    (lambda: projected_value(
        1, months_ahead=73, **PLAYER), "transfer_projection_months"),
    (lambda: value_range(
        1_000_000, spread_bp=9_001, **PLAYER), "transfer_spread"),
])
def test_valuation_refusals(call: object, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == code
