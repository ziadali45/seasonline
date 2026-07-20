"""Transfer valuation: age curve, contract, performance, injury."""

import pytest

from seasonline.errors import RefusalError
from seasonline.transfer_valuation import (
    age_factor_bp,
    contract_factor_bp,
    injury_factor_bp,
    performance_factor_bp,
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
