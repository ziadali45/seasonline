"""Sponsor valuation: exposure, rate card, exclusivity, make-good."""

import pytest

from seasonline.errors import RefusalError
from seasonline.sponsor_valuation import (
    exposure_impressions,
    media_value_cents,
    sponsor_value,
)


def test_exposure_impressions_and_visibility() -> None:
    assert exposure_impressions(10, 90, audience=100_000) == 90_000_000
    assert exposure_impressions(10, 90, audience=100_000,
                                visibility_bp=5_000) == 45_000_000
    assert exposure_impressions(1, 1, audience=3,
                                visibility_bp=5_000) == 2  # 1.5 rounds up


def test_media_value_rate_card() -> None:
    assert media_value_cents(90_000_000, rate_cents_per_thousand=2_500) \
        == 225_000_000
    assert media_value_cents(0, rate_cents_per_thousand=2_500) == 0
    assert media_value_cents(1_500, rate_cents_per_thousand=333) == 500
    assert media_value_cents(999, rate_cents_per_thousand=1_000) == 999


def test_sponsor_value_with_exclusivity() -> None:
    plain = sponsor_value(10, 90, audience=100_000,
                          rate_cents_per_thousand=2_500)
    assert plain.impressions == 90_000_000
    assert plain.base_value_cents == 225_000_000
    assert plain.exclusivity_premium_cents == 0
    assert plain.total_value_cents == 225_000_000
    exclusive = sponsor_value(10, 90, audience=100_000,
                              rate_cents_per_thousand=2_500,
                              exclusivity_bp=2_500)
    assert exclusive.exclusivity_premium_cents == 56_250_000
    assert exclusive.total_value_cents == 281_250_000


@pytest.mark.parametrize("call,code", [
    (lambda: exposure_impressions(0, 90, audience=1), "sponsor_boards"),
    (lambda: exposure_impressions(1, 0, audience=1), "sponsor_minutes"),
    (lambda: exposure_impressions(1, 90, audience=0), "sponsor_audience"),
    (lambda: exposure_impressions(1, 90, audience=1, visibility_bp=0),
     "sponsor_visibility"),
    (lambda: media_value_cents(-1, rate_cents_per_thousand=1),
     "sponsor_impressions"),
    (lambda: media_value_cents(1, rate_cents_per_thousand=0), "sponsor_rate"),
    (lambda: sponsor_value(1, 90, audience=1, rate_cents_per_thousand=1,
                           exclusivity_bp=20_001), "sponsor_exclusivity"),
])
def test_exposure_refusals(call: object, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == code
