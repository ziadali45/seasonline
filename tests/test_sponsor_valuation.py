"""Sponsor valuation: exposure, rate card, exclusivity, make-good."""

import pytest

from seasonline.errors import RefusalError
from seasonline.sponsor_valuation import (
    SponsorAsset,
    delivery_bp,
    effective_rate_cents,
    exposure_impressions,
    make_good,
    media_value_cents,
    package_value,
    renewal_value_cents,
    required_minutes,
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


def test_make_good_shortfall_credit() -> None:
    owed = make_good(90_000_000, 72_000_000, rate_cents_per_thousand=2_500,
                     exclusivity_bp=2_500)
    assert owed.shortfall_impressions == 18_000_000
    assert owed.delivery_bp == 8_000
    assert owed.credit_cents == 56_250_000
    met = make_good(90_000_000, 99_000_000, rate_cents_per_thousand=2_500)
    assert met.shortfall_impressions == 0 and met.credit_cents == 0
    assert met.delivery_bp == 11_000
    assert delivery_bp(45, 90) == 5_000


def test_package_value_sums_assets_and_premium_once() -> None:
    package = package_value((
        SponsorAsset("pitch boards", 10, 90, 100_000, 2_500),
        SponsorAsset("interview backdrop", 2, 30, 100_000, 1_000,
                     visibility_bp=5_000),
    ), exclusivity_bp=1_000)
    assert [name for name, _ in package.assets] == [
        "pitch boards", "interview backdrop"]
    assert package.impressions == 93_000_000
    assert package.base_value_cents == 228_000_000
    assert package.exclusivity_premium_cents == 22_800_000
    assert package.total_value_cents == 250_800_000


@pytest.mark.parametrize("call,code", [
    (lambda: make_good(
        0, 0, rate_cents_per_thousand=1), "sponsor_guarantee"),
    (lambda: delivery_bp(-1, 10),
     "sponsor_delivered"),
    (lambda: package_value(()),
     "sponsor_no_assets"),
])
def test_make_good_refusals(call: object, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == code


def test_required_minutes_reaches_target_exactly() -> None:
    minutes = required_minutes(225_000_000, 10, audience=100_000,
                               rate_cents_per_thousand=2_500)
    assert minutes == 90
    one_more = required_minutes(225_000_001, 10, audience=100_000,
                                rate_cents_per_thousand=2_500)
    assert one_more == 91
    assert required_minutes(1, 10, audience=100_000,
                            rate_cents_per_thousand=2_500) == 1
    exclusive = required_minutes(281_250_000, 10, audience=100_000,
                                 rate_cents_per_thousand=2_500,
                                 exclusivity_bp=2_500)
    assert exclusive == 90


def test_effective_rate_tiers_and_renewal() -> None:
    tiers = ((10_000_000, 500), (50_000_000, 1_000), (100_000_000, 2_000))
    assert effective_rate_cents(2_500, 5_000_000, tiers=tiers) == 2_500
    assert effective_rate_cents(2_500, 50_000_000, tiers=tiers) == 2_250
    assert effective_rate_cents(2_500, 500_000_000, tiers=tiers) == 2_000
    assert effective_rate_cents(2_500, 500_000_000, tiers=()) == 2_500
    assert renewal_value_cents(100_000_000, audience_growth_bp=1_000,
                               rate_inflation_bp=500) == 115_500_000
    assert renewal_value_cents(100_000_000, audience_growth_bp=-1_000,
                               rate_inflation_bp=0) == 90_000_000


@pytest.mark.parametrize("call,code", [
    (lambda: required_minutes(
        0, 1, audience=1, rate_cents_per_thousand=1), "sponsor_target"),
    (lambda: effective_rate_cents(100, 0, tiers=((10, 1), (10, 2))),
     "sponsor_tier_order"),
    (lambda: renewal_value_cents(100, audience_growth_bp=-9_001,
                          rate_inflation_bp=0), "sponsor_renewal_bp"),
])
def test_planning_refusals(call: object, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == code
