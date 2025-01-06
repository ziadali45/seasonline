"""Certification expiry forecast: expired paperwork blocks by name."""

from seasonline.errors import InputError
from seasonline.readiness_forecast import CertFact, certification_expiry_forecast
from tests.factories import assert_refusals

CERT_FACTS = (
    CertFact("venue", "Arena", "insurance", "2026-08-01"),
    CertFact("venue", "Arena", "licence", "2026-09-20"),
    CertFact("official", "Ref One", "licence", "2026-11-15"),
    CertFact("official", "Ref Two", "licence", "2027-06-01"),
    CertFact("venue", "Dome", "insurance", None),
    CertFact("venue", "Dome", "insurance", "2025-01-01", "superseded"),
)


def test_certification_forecast_buckets_and_blockers() -> None:
    cert_verdict = certification_expiry_forecast(CERT_FACTS, as_of="2026-09-01")
    assert dict(cert_verdict.cert_buckets) == {
        "expired": 1, "within_30_days": 1, "within_90_days": 1,
        "within_180_days": 0, "later": 1, "no_expiry": 1}
    assert cert_verdict.cert_total == 5
    assert cert_verdict.cert_expired == ("venue:Arena:insurance:31d_overdue",)
    assert cert_verdict.cert_expiring_90 == 3
    assert cert_verdict.cert_share_90_bp == 6000
    assert cert_verdict.cert_next_expiry == "2026-09-20"
    assert cert_verdict.cert_blockers == (
        "certification_expired:1", "certification_no_expiry:1")


def test_certification_forecast_empty_is_clean() -> None:
    cert_empty = certification_expiry_forecast((), as_of="2026-09-01")
    assert cert_empty.cert_total == 0 and cert_empty.cert_blockers == ()
    assert cert_empty.cert_next_expiry is None


def test_certification_forecast_refusals() -> None:
    assert_refusals((
        ("cert_owner_type", lambda: certification_expiry_forecast(
            (CertFact("club", "Arena", "licence", None),), as_of="2026-09-01")),
        ("cert_owner", lambda: certification_expiry_forecast(
            (CertFact("venue", " ", "licence", None),), as_of="2026-09-01")),
        ("cert_kind", lambda: certification_expiry_forecast(
            (CertFact("venue", "Arena", "", None),), as_of="2026-09-01")),
    ), InputError)
