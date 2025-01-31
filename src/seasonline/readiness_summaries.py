"""One-row readiness summary views over the forecast engines.

Venue, official and certification boards read these rows instead
of re-deriving counts from verdict tuples, so every readiness
surface presents the numbers the pure engines judged.
"""

from __future__ import annotations

from collections.abc import Sequence

from seasonline.readiness_forecast import (
    CertFact,
    DivisionVenueRollup,
    GradeCoverage,
    OfficialFact,
    VenueReadiness,
    certification_expiry_forecast,
    division_readiness,
    division_venue_rollup,
    official_grade_coverage,
    venue_readiness,
)


def division_readiness_summary(
        venue_rollup: DivisionVenueRollup,
        coverage: GradeCoverage) -> dict[str, object]:
    """One-row division readiness verdict for boards."""
    readiness_verdict = division_readiness(venue_rollup, coverage)
    return {"ready": readiness_verdict.division_ready,
            "score_basis_points": readiness_verdict.division_score_bp,
            "venues": venue_rollup.rollup_venues,
            "venues_ready": venue_rollup.rollup_ready,
            "officials_eligible": coverage.coverage_eligible,
            "officials_shortfall": coverage.coverage_shortfall,
            "required_level": coverage.coverage_required_level,
            "blockers": list(readiness_verdict.division_blockers)}


def certification_forecast_summary(
        facts: Sequence[CertFact], *, as_of: str) -> dict[str, object]:
    """One-row certification expiry forecast for boards."""
    cert_verdict = certification_expiry_forecast(facts, as_of=as_of)
    return {"as_of": as_of, "documents": cert_verdict.cert_total,
            "buckets": dict(cert_verdict.cert_buckets),
            "expiring_within_90_days": cert_verdict.cert_expiring_90,
            "next_expiry": cert_verdict.cert_next_expiry,
            "blockers": list(cert_verdict.cert_blockers)}


def official_coverage_summary(facts: Sequence[OfficialFact], *,
                              division_tier: int,
                              fixtures_per_week: int = 1,
                              crew_per_fixture: int = 1) -> dict[str, object]:
    """One-row official grade coverage verdict for boards."""
    coverage_verdict = official_grade_coverage(
        facts, division_tier=division_tier,
        fixtures_per_week=fixtures_per_week,
        crew_per_fixture=crew_per_fixture)
    return {"division_tier": coverage_verdict.coverage_tier,
            "required_level": coverage_verdict.coverage_required_level,
            "eligible_officials": coverage_verdict.coverage_eligible,
            "demand": fixtures_per_week * crew_per_fixture,
            "shortfall": coverage_verdict.coverage_shortfall,
            "by_level": dict(coverage_verdict.coverage_by_level),
            "blockers": list(coverage_verdict.coverage_blockers)}


def venue_readiness_summary(*, status: str, capacity: int | None,
                            pitches: int, surface: str | None,
                            floodlights: bool, division_tier: int,
                            cert_expired: int = 0) -> dict[str, object]:
    """One-row venue readiness verdict for boards."""
    venue_verdict = venue_readiness(
        status=status, capacity=capacity, pitches=pitches,
        surface=surface, floodlights=floodlights,
        division_tier=division_tier, cert_expired=cert_expired)
    return {"ready": venue_verdict.venue_ready,
            "level": venue_verdict.venue_level,
            "capacity": venue_verdict.venue_capacity,
            "pitches": venue_verdict.venue_pitches,
            "division_tier": division_tier,
            "blockers": list(venue_verdict.venue_blockers)}


def venue_rollup_summary(
        venues: Sequence[tuple[str, VenueReadiness]]) -> dict[str, object]:
    """One-row division venue rollup verdict for boards."""
    rollup_verdict = division_venue_rollup(venues)
    return {"venues": rollup_verdict.rollup_venues,
            "ready": rollup_verdict.rollup_ready,
            "blocked": list(rollup_verdict.rollup_blocked),
            "total_capacity": rollup_verdict.rollup_total_capacity,
            "total_pitches": rollup_verdict.rollup_total_pitches,
            "blockers": list(rollup_verdict.rollup_blockers)}
