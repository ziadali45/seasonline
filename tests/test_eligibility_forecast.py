"""Registration expiry forecast: buckets, risk teams, blockers."""

from seasonline.eligibility_forecast import (
    ExpiryFact,
    age_band_of,
    registration_expiry_forecast,
)
from seasonline.errors import InputError
from tests.factories import assert_refusals

FACTS = (
    ExpiryFact("Ana", "Alpha", "2026-08-15"),
    ExpiryFact("Ben", "Alpha", "2026-09-20"),
    ExpiryFact("Cid", "Beta", "2026-11-15"),
    ExpiryFact("Dee", "Beta", "2027-02-15"),
    ExpiryFact("Eli", "Gamma", "2027-09-01"),
    ExpiryFact("Fay", "Gamma", None),
)


def test_expiry_forecast_buckets_and_risk() -> None:
    forecast = registration_expiry_forecast(FACTS, as_of="2026-09-01")
    assert dict(forecast.forecast_buckets) == {
        "already_expired": 1, "within_30_days": 1, "within_90_days": 1,
        "within_180_days": 1, "later": 1, "no_expiry_recorded": 1}
    assert forecast.forecast_total == 6
    assert forecast.forecast_expiring_90 == 3
    assert forecast.forecast_share_90_bp == 5000
    assert forecast.forecast_earliest == "2026-08-15"
    assert forecast.forecast_teams_at_risk == (("Alpha", 2), ("Beta", 1))
    assert forecast.forecast_blockers == (
        "approved_but_expired:1", "expiry_not_recorded:1")


def test_expiry_forecast_empty_and_clean() -> None:
    empty = registration_expiry_forecast((), as_of="2026-09-01")
    assert empty.forecast_total == 0 and empty.forecast_share_90_bp == 0
    assert empty.forecast_earliest is None and empty.forecast_blockers == ()
    clean = registration_expiry_forecast(
        (ExpiryFact("Ana", "Alpha", "2027-09-01"),), as_of="2026-09-01")
    assert clean.forecast_blockers == () and clean.forecast_expiring_90 == 0


def test_age_band_of_matches_census_bands() -> None:
    assert [age_band_of(age) for age in (15, 16, 18, 21, 25)] == [
        "under_16", "age_16_17", "age_18_20", "age_21_24", "age_25_plus"]


def test_expiry_forecast_refusals() -> None:
    assert_refusals((
        ("expiry_player", lambda: registration_expiry_forecast(
            (ExpiryFact(" ", "Alpha", None),), as_of="2026-09-01")),
        ("expiry_team", lambda: registration_expiry_forecast(
            (ExpiryFact("Ana", "", None),), as_of="2026-09-01")),
        ("forecast_age", lambda: age_band_of(-1)),
    ), InputError)
