"""Certification expiry forecast: expired paperwork blocks by name."""

from seasonline.errors import InputError
from seasonline.readiness_forecast import CertFact, certification_expiry_forecast
from seasonline.repository import Repository
from tests.factories import assert_refusals

CERT_FACTS = (CertFact("venue", "Arena", "insurance", "2026-08-01"),
    CertFact("venue", "Arena", "licence", "2026-09-20"),
    CertFact("official", "Ref One", "licence", "2026-11-15"),
    CertFact("official", "Ref Two", "licence", "2027-06-01"),
    CertFact("venue", "Dome", "insurance", None),
    CertFact("venue", "Dome", "insurance", "2025-01-01", "superseded"),)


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
    assert cert_verdict.cert_blockers == ("certification_expired:1", "certification_no_expiry:1")


def test_certification_forecast_empty_is_clean() -> None:
    cert_empty = certification_expiry_forecast((), as_of="2026-09-01")
    assert cert_empty.cert_total == 0 and cert_empty.cert_blockers == ()
    assert cert_empty.cert_next_expiry is None


def test_certification_forecast_refusals() -> None:
    assert_refusals((("cert_owner_type", lambda: certification_expiry_forecast(
            (CertFact("club", "Arena", "licence", None),), as_of="2026-09-01")),
        ("cert_owner", lambda: certification_expiry_forecast(
            (CertFact("venue", " ", "licence", None),), as_of="2026-09-01")),
        ("cert_kind", lambda: certification_expiry_forecast(
            (CertFact("venue", "Arena", "", None),), as_of="2026-09-01")),), InputError)


def test_certification_forecast_board_over_documents(repo: Repository) -> None:
    from seasonline.readiness_forecast import certification_forecast_board
    from tests.factories import ACTOR, AT, league_setup

    cert_setup = league_setup(repo)
    repo.create("document", {"owner_type": "venue",
                             "owner_id": int(cert_setup["venue"]["id"]),
                             "title": "Arena insurance",
                             "document_type": "insurance",
                             "expires_on": "2026-08-01"},
                actor=ACTOR, at=AT, status="valid")
    cert_board = certification_forecast_board(repo, as_of="2026-09-01")
    assert cert_board["total"] == 1
    assert cert_board["buckets"]["expired"] == 1
    assert cert_board["blockers"] == ["certification_expired:1"]
    cert_filtered = certification_forecast_board(
        repo, as_of="2026-09-01", owner_type="official")
    assert cert_filtered["total"] == 0


def test_official_grade_coverage_by_tier() -> None:
    from seasonline.readiness_forecast import (
        OfficialFact,
        official_grade_coverage,
        required_official_level,
    )

    assert [required_official_level(tier) for tier in (1, 2, 8, 12)] == [8, 7, 1, 1]
    grade_facts = (
        OfficialFact("Ref One", "referee", 9),
        OfficialFact("Ref Two", "referee", 8),
        OfficialFact("Ref Three", "assistant", 6),
        OfficialFact("Ref Four", "referee", 10, "suspended"),
    )
    grade_verdict = official_grade_coverage(
        grade_facts, division_tier=1, fixtures_per_week=2, crew_per_fixture=2)
    assert grade_verdict.coverage_required_level == 8
    assert grade_verdict.coverage_eligible == 2
    assert grade_verdict.coverage_by_level == ((9, 1), (8, 1))
    assert grade_verdict.coverage_shortfall == 2
    assert grade_verdict.coverage_blockers == ("official_grade_shortfall:2",)
    grade_lower = official_grade_coverage(grade_facts, division_tier=6)
    assert grade_lower.coverage_eligible == 3
    assert grade_lower.coverage_blockers == ()
    assert_refusals((("coverage_tier", lambda: required_official_level(0)),
        ("grade_level", lambda: official_grade_coverage(
            (OfficialFact("Ref", "referee", 11),), division_tier=1)),
        ("coverage_crew", lambda: official_grade_coverage(
            (), division_tier=1, crew_per_fixture=0)),), InputError)


def test_division_official_coverage_board(repo: Repository) -> None:
    from seasonline.readiness_forecast import division_official_coverage
    from tests.factories import league_setup, make_official

    coverage_setup = league_setup(repo)
    make_official(repo, "Senior Ref", qualification_level=9)
    make_official(repo, "Junior Ref", qualification_level=3)
    coverage_board = division_official_coverage(
        repo, int(coverage_setup["division"]["id"]), as_of="2026-09-01",
        fixtures_per_week=2)
    assert coverage_board["tier"] == 1
    assert coverage_board["required_level"] == 8
    assert coverage_board["eligible_officials"] == 1
    assert coverage_board["shortfall"] == 1
    assert coverage_board["by_level"] == {"9": 1}


def test_venue_readiness_judges_status_level_and_paperwork() -> None:
    from seasonline.readiness_forecast import venue_readiness

    ready_verdict = venue_readiness(
        status="active", capacity=6000, pitches=2, surface="grass",
        floodlights=True, division_tier=4)
    assert ready_verdict.venue_ready is True
    assert ready_verdict.venue_level == "C"
    closed_verdict = venue_readiness(
        status="maintenance", capacity=6000, pitches=2, surface="grass",
        floodlights=True, division_tier=4, cert_expired=1)
    assert closed_verdict.venue_ready is False
    assert closed_verdict.venue_blockers == (
        "venue_status:maintenance", "certification_expired:1")
    small_verdict = venue_readiness(
        status="active", capacity=None, pitches=1, surface=None,
        floodlights=False, division_tier=1)
    assert "capacity_not_recorded" in small_verdict.venue_blockers
    assert any(blocker.startswith("certification_level:")
               for blocker in small_verdict.venue_blockers)


def test_venue_readiness_board_and_rollup(repo: Repository) -> None:
    from seasonline.readiness_forecast import (
        division_venue_rollup,
        venue_readiness,
        venue_readiness_board,
    )
    from tests.factories import league_setup

    venue_setup = league_setup(repo)
    venue_board = venue_readiness_board(
        repo, int(venue_setup["venue"]["id"]), as_of="2026-09-01",
        division_tier=8)
    assert venue_board["venue"] == venue_setup["venue"]["name"]
    assert venue_board["expired_certificates"] == 0
    rollup_verdict = division_venue_rollup((
        ("Arena", venue_readiness(status="active", capacity=6000, pitches=2,
                                  surface="grass", floodlights=True,
                                  division_tier=4)),
        ("Dome", venue_readiness(status="closed", capacity=9000, pitches=3,
                                 surface="grass", floodlights=True,
                                 division_tier=4))))
    assert rollup_verdict.rollup_ready == 1
    assert rollup_verdict.rollup_blocked == ("Dome",)
    assert rollup_verdict.rollup_total_capacity == 6000
    assert rollup_verdict.rollup_blockers == ()
    assert division_venue_rollup(()).rollup_blockers == ("no_venues_recorded",)


def test_official_expiry_and_division_venue_rollup(repo: Repository) -> None:
    from seasonline.readiness_forecast import (
        division_venue_rollup_board,
        official_expiry_forecast,
    )
    from tests.factories import league_setup, make_official

    expiry_setup = league_setup(repo)
    make_official(repo, "Unlicensed Ref", qualification_level=5)
    expiry_board = official_expiry_forecast(repo, as_of="2026-09-01")
    assert expiry_board["unlicensed_officials"] == ["Unlicensed Ref"]
    assert "officials_without_licence:1" in expiry_board["blockers"]
    rollup_board = division_venue_rollup_board(
        repo, int(expiry_setup["division"]["id"]), as_of="2026-09-01")
    assert rollup_board["division"] == expiry_setup["division"]["name"]
    assert rollup_board["venues"] == len(rollup_board["grounds"])


def test_division_readiness_combines_venue_and_officials() -> None:
    from seasonline.readiness_forecast import (
        DivisionVenueRollup,
        GradeCoverage,
        division_readiness,
    )

    readiness_verdict = division_readiness(
        DivisionVenueRollup(2, 1, ("Dome",), 6000, 2, ()),
        GradeCoverage(1, 8, 2, ((9, 2),), 2,
                      ("official_grade_shortfall:2",)))
    assert readiness_verdict.division_ready is False
    assert readiness_verdict.division_blockers == (
        "official:official_grade_shortfall:2",)
    assert readiness_verdict.division_score_bp == 5000
    readiness_clean = division_readiness(
        DivisionVenueRollup(1, 1, (), 6000, 2, ()),
        GradeCoverage(4, 5, 4, ((6, 4),), 0, ()))
    assert readiness_clean.division_ready is True
    assert readiness_clean.division_score_bp == 10000


def test_division_readiness_summary_row() -> None:
    from seasonline.readiness_forecast import (
        DivisionVenueRollup,
        GradeCoverage,
    )
    from seasonline.readiness_summaries import division_readiness_summary

    readiness_row = division_readiness_summary(
        DivisionVenueRollup(2, 2, (), 9000, 4, ()),
        GradeCoverage(2, 7, 3, ((8, 3),), 1,
                      ("official_shortfall:1",)))
    assert readiness_row["ready"] is False
    assert readiness_row["venues_ready"] == 2
    assert readiness_row["officials_shortfall"] == 1
    assert readiness_row["blockers"] == ["official:official_shortfall:1"]


def test_certification_forecast_summary_row() -> None:
    from seasonline.readiness_summaries import certification_forecast_summary

    cert_row = certification_forecast_summary(CERT_FACTS, as_of="2026-09-01")
    assert cert_row["documents"] == 5
    assert cert_row["next_expiry"] == "2026-09-20"
    assert cert_row["expiring_within_90_days"] == 3


def test_official_coverage_summary_row() -> None:
    from seasonline.readiness_forecast import OfficialFact
    from seasonline.readiness_summaries import official_coverage_summary

    coverage_row = official_coverage_summary(
        (OfficialFact("Ref A", "referee", 9),
         OfficialFact("Ref B", "referee", 8),
         OfficialFact("Ref C", "assistant", 8),
         OfficialFact("Ref D", "referee", 3)),
        division_tier=1, fixtures_per_week=4)
    assert coverage_row["required_level"] == 8
    assert coverage_row["eligible_officials"] == 3
    assert coverage_row["shortfall"] == 1


def test_venue_summaries() -> None:
    from seasonline.readiness_forecast import venue_readiness
    from seasonline.readiness_summaries import (
        venue_readiness_summary,
        venue_rollup_summary,
    )

    venue_row = venue_readiness_summary(
        status="active", capacity=6000, pitches=2, surface="grass",
        floodlights=True, division_tier=4)
    assert venue_row["ready"] is True and venue_row["level"] == "C"
    dome_verdict = venue_readiness(
        status="closed", capacity=9000, pitches=3, surface="grass",
        floodlights=True, division_tier=4)
    rollup_row = venue_rollup_summary((
        ("Arena", venue_readiness(status="active", capacity=6000, pitches=2,
                                  surface="grass", floodlights=True,
                                  division_tier=4)),
        ("Dome", dome_verdict)))
    assert rollup_row["ready"] == 1 and rollup_row["blocked"] == ["Dome"]
    assert rollup_row["total_capacity"] == 6000


def test_division_readiness_board_combines_sides(
        repo: Repository) -> None:
    from seasonline.readiness_summaries import division_readiness_board
    from tests.factories import league_setup, make_official

    readiness_setup = league_setup(repo)
    make_official(repo, "Ready Ref", qualification_level=9)
    readiness_board = division_readiness_board(
        repo, int(readiness_setup["division"]["id"]), as_of="2026-09-01")
    assert readiness_board["division"] == readiness_setup["division"]["name"]
    assert readiness_board["eligible_officials"] >= 1
    assert isinstance(readiness_board["ready"], bool)


def test_readiness_board_summaries(repo: Repository) -> None:
    from seasonline.readiness_summaries import (
        certification_board_summary,
        official_expiry_summary,
        venue_board_summary,
    )
    from tests.factories import league_setup, make_official

    board_setup = league_setup(repo)
    make_official(repo, "Board Ref", qualification_level=5)
    cert_row = certification_board_summary(repo, as_of="2026-09-01")
    assert isinstance(cert_row["total"], int)
    expiry_row = official_expiry_summary(repo, as_of="2026-09-01")
    assert "Board Ref" in expiry_row["unlicensed_officials"]
    venue_row = venue_board_summary(
        repo, int(board_setup["venue"]["id"]), as_of="2026-09-01",
        division_tier=8)
    assert venue_row["venue_id"] == int(board_setup["venue"]["id"])


def test_league_and_division_readiness_summaries(
        repo: Repository) -> None:
    from seasonline.readiness_summaries import (
        division_readiness_blockers,
        league_readiness_summary,
    )
    from tests.factories import league_setup, make_official

    league_setup_row = league_setup(repo)
    make_official(repo, "League Ref", qualification_level=5)
    league_row = league_readiness_summary(repo, as_of="2026-09-01")
    assert "League Ref" in league_row["unlicensed_officials"]
    assert league_row["ready"] is False
    blockers_row = division_readiness_blockers(
        repo, int(league_setup_row["division"]["id"]), as_of="2026-09-01")
    assert blockers_row["division"] == league_setup_row["division"]["name"]
    assert isinstance(blockers_row["venue_blockers"], list)
