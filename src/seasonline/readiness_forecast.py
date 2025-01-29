"""Venue and official readiness: certification expiry and coverage.

A venue or official is ready only while its paperwork is.  This
module forecasts certification and licence expiry from document
facts, judges official grade coverage per division tier, and
combines venue facts into one readiness verdict.  Pure functions
over plain facts; adapters read stored documents, officials and
venues into them.  Nothing is derated or extended silently --
expired means expired, named with the days overdue.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _ready_bad
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.timeutil import expiry_bucket, parse_date

CERT_OWNERS = ("venue", "official", "league", "team", "player")
CERT_BUCKETS = ("expired", "within_30_days", "within_90_days",
                "within_180_days", "later", "no_expiry")


class CertFact(NamedTuple):
    """One certification document: owner, kind and expiry."""

    cert_owner_type: str
    cert_owner: str
    cert_kind: str
    cert_expires_on: str | None
    cert_status: str = "valid"


class CertForecast(NamedTuple):
    """Certification expiry forecast across owners."""

    cert_buckets: tuple[tuple[str, int], ...]
    cert_total: int
    cert_expired: tuple[str, ...]
    cert_expiring_90: int
    cert_share_90_bp: int
    cert_next_expiry: str | None
    cert_blockers: tuple[str, ...]


def certification_expiry_forecast(facts: Sequence[CertFact], *,
                                  as_of: str) -> CertForecast:
    """Forecast certification expiry for venues and officials.

    Only ``valid`` and ``expiring`` documents count -- a superseded
    or already-marked-expired document is history, not readiness.
    A valid document whose expiry has passed blocks by name: the
    stored status and the calendar disagree, and the calendar wins.
    ``cert_next_expiry`` is the soonest future expiry, the date the
    next renewal must beat.
    """
    cert_day = parse_date(as_of, field="as_of")
    cert_counts = dict.fromkeys(CERT_BUCKETS, 0)
    cert_expired_names: list[str] = []
    cert_future_dates: list[str] = []
    cert_live_total = 0
    for cert_fact in facts:
        _ready_bad(cert_fact.cert_owner_type not in CERT_OWNERS, "cert_owner_type",
                   f"certification owner must be one of {CERT_OWNERS}")
        _ready_bad(not cert_fact.cert_owner.strip(), "cert_owner",
                   "certification fact must name its owner")
        _ready_bad(not cert_fact.cert_kind.strip(), "cert_kind",
                   "certification fact must name its kind")
        if cert_fact.cert_status not in ("valid", "expiring"):
            continue
        cert_live_total += 1
        if cert_fact.cert_expires_on is None:
            cert_counts["no_expiry"] += 1
            continue
        cert_expires = parse_date(cert_fact.cert_expires_on, field="expires_on")
        cert_days = (cert_expires - cert_day).days
        cert_counts[expiry_bucket(cert_days, expired_label="expired", none_label="no_expiry")] += 1
        if cert_days < 0:
            cert_expired_names.append( f"{cert_fact.cert_owner_type}:{cert_fact.cert_owner}:"
                f"{cert_fact.cert_kind}:{-cert_days}d_overdue")
        else:
            cert_future_dates.append(cert_expires.isoformat())
    cert_expiring_90 = sum(cert_counts[bucket] for bucket in
                           ("expired", "within_30_days", "within_90_days"))
    return CertForecast( cert_buckets=tuple((bucket, cert_counts[bucket])
                           for bucket in CERT_BUCKETS), cert_total=cert_live_total,
        cert_expired=tuple(sorted(cert_expired_names)), cert_expiring_90=cert_expiring_90,
        cert_share_90_bp=basis_points_of(cert_expiring_90, cert_live_total),
        cert_next_expiry=min(cert_future_dates) if cert_future_dates else None, cert_blockers=tuple(
            blocker for blocker in ( f"certification_expired:{len(cert_expired_names)}"
                if cert_expired_names else "", f"certification_no_expiry:{cert_counts['no_expiry']}"
                if cert_counts["no_expiry"] else "") if blocker))


def certification_forecast_board(repo: Repository, *, as_of: str,
                                 owner_type: str | None = None, ) -> dict[str, object]:
    """Certification expiry forecast over stored documents.

    Owner names resolve per owner type in one query per type --
    venues and officials by name, other owners by id label -- so
    an expired licence names whose it is.  ``owner_type`` narrows
    the board to one owner kind; an unknown kind refuses through
    the pure forecast's own validation by way of a probe fact is
    avoided: the filter is checked here against the same tuple.
    """
    _ready_bad(owner_type is not None and owner_type not in CERT_OWNERS, "cert_owner_type",
               f"certification owner must be one of {CERT_OWNERS}")
    cert_rows = repo.store.query( "SELECT owner_type, owner_id, document_type, expires_on, status"
        " FROM documents WHERE status IN ('valid', 'expiring')"
        " ORDER BY expires_on, owner_type, owner_id")
    cert_venue_names = {int(str(row["id"])): str(row["name"]) for row in
                        repo.store.query("SELECT id, name FROM venues")}
    cert_official_names = {int(str(row["id"])): str(row["full_name"]) for row in
                           repo.store.query("SELECT id, full_name FROM officials")}
    cert_facts = []
    for cert_row in cert_rows:
        cert_kind_owner = str(cert_row["owner_type"])
        if owner_type is not None and cert_kind_owner != owner_type:
            continue
        cert_owner_id = int(str(cert_row["owner_id"]))
        if cert_kind_owner == "venue":
            cert_owner_name = cert_venue_names.get(cert_owner_id, f"venue:{cert_owner_id}")
        elif cert_kind_owner == "official":
            cert_owner_name = cert_official_names.get( cert_owner_id, f"official:{cert_owner_id}")
        else:
            cert_owner_name = f"{cert_kind_owner}:{cert_owner_id}"
        cert_facts.append(CertFact( cert_owner_type=cert_kind_owner, cert_owner=cert_owner_name,
            cert_kind=str(cert_row["document_type"]), cert_expires_on=(str(cert_row["expires_on"])
                             if cert_row["expires_on"] is not None else None),
            cert_status=str(cert_row["status"])))
    cert_verdict = certification_expiry_forecast(tuple(cert_facts), as_of=as_of)
    return {"as_of": as_of, "owner_type": owner_type, "total": cert_verdict.cert_total,
            "buckets": dict(cert_verdict.cert_buckets), "expired": list(cert_verdict.cert_expired),
            "expiring_within_90_days": cert_verdict.cert_expiring_90,
            "share_within_90_basis_points": cert_verdict.cert_share_90_bp,
            "next_expiry": cert_verdict.cert_next_expiry,
            "blockers": list(cert_verdict.cert_blockers)}


class OfficialFact(NamedTuple):
    """One official's grade and availability for coverage judging."""

    grade_name: str
    grade_role: str
    grade_level: int
    grade_status: str = "active"


class GradeCoverage(NamedTuple):
    """Official grade coverage against a division tier's floor."""

    coverage_tier: int
    coverage_required_level: int
    coverage_eligible: int
    coverage_by_level: tuple[tuple[int, int], ...]
    coverage_shortfall: int
    coverage_blockers: tuple[str, ...]


def required_official_level(division_tier: int) -> int:
    """Minimum qualification level a division tier demands.

    Tier 1 (top) demands level 8 officials, easing one level per
    tier to a floor of level 1 at tier 8 and below -- a junior
    division still needs a qualified official, never none.
    """
    _ready_bad(not 1 <= division_tier <= 20, "coverage_tier", "division tier must lie in 1..20")
    return max(9 - division_tier, 1)


def official_grade_coverage(facts: Sequence[OfficialFact], *, division_tier: int,
                            fixtures_per_week: int = 1,
                            crew_per_fixture: int = 1) -> GradeCoverage:
    """Judge whether enough qualified officials cover a division.

    Demand is fixtures times crew; supply is active officials at
    or above the tier's required level.  Unavailable, suspended
    and retired officials never count, however senior -- coverage
    on paper that cannot take a fixture is not coverage.  The
    by-level tally counts eligible officials only, best first.
    """
    coverage_required = required_official_level(division_tier)
    _ready_bad(not 1 <= fixtures_per_week <= 100, "coverage_fixtures",
               "fixtures per week must lie in 1..100")
    _ready_bad(not 1 <= crew_per_fixture <= 10, "coverage_crew",
               "crew per fixture must lie in 1..10")
    coverage_by_level: dict[int, int] = {}
    for coverage_fact in facts:
        _ready_bad(not coverage_fact.grade_name.strip(), "grade_name",
                   "official fact must name the official")
        _ready_bad(not 1 <= coverage_fact.grade_level <= 10, "grade_level",
                   "qualification level must lie in 1..10")
        if coverage_fact.grade_status != "active":
            continue
        if coverage_fact.grade_level >= coverage_required:
            coverage_by_level[coverage_fact.grade_level] = \
                coverage_by_level.get(coverage_fact.grade_level, 0) + 1
    coverage_eligible = sum(coverage_by_level.values())
    coverage_demand = fixtures_per_week * crew_per_fixture
    coverage_shortfall = max(coverage_demand - coverage_eligible, 0)
    return GradeCoverage(
        coverage_tier=division_tier, coverage_required_level=coverage_required,
        coverage_eligible=coverage_eligible,
        coverage_by_level=tuple(sorted(coverage_by_level.items(), reverse=True)),
        coverage_shortfall=coverage_shortfall,
        coverage_blockers=((f"official_grade_shortfall:{coverage_shortfall}",)
                           if coverage_shortfall else ()))


def division_official_coverage(repo: Repository, division_id: int, *,
                               as_of: str, fixtures_per_week: int = 1,
                               crew_per_fixture: int = 1) -> dict[str, object]:
    """Official grade coverage for one division at its tier.

    Supply is every active official in the league register -- the
    pool appointments actually draw from -- judged against the
    level this division's tier demands.  A top-tier division with
    two level-8 officials and four fixtures a week is short, and
    the board says by how many, not merely that cover is thin.
    """
    coverage_division = repo.get("division", division_id)
    parse_date(as_of, field="as_of")
    coverage_rows = repo.store.query(
        "SELECT full_name, role, qualification_level, status FROM officials"
        " ORDER BY qualification_level DESC, full_name, id")
    coverage_verdict = official_grade_coverage(tuple(
        OfficialFact(grade_name=str(coverage_row["full_name"]),
                     grade_role=str(coverage_row["role"]),
                     grade_level=int(str(coverage_row["qualification_level"])),
                     grade_status=str(coverage_row["status"]))
        for coverage_row in coverage_rows),
        division_tier=int(str(coverage_division["tier"])),
        fixtures_per_week=fixtures_per_week, crew_per_fixture=crew_per_fixture)
    return {"division_id": division_id, "division": coverage_division["name"],
            "tier": coverage_verdict.coverage_tier, "as_of": as_of,
            "required_level": coverage_verdict.coverage_required_level,
            "eligible_officials": coverage_verdict.coverage_eligible,
            "by_level": {str(level): count for level, count
                         in coverage_verdict.coverage_by_level},
            "fixtures_per_week": fixtures_per_week,
            "crew_per_fixture": crew_per_fixture,
            "shortfall": coverage_verdict.coverage_shortfall,
            "blockers": list(coverage_verdict.coverage_blockers)}


class VenueReadiness(NamedTuple):
    """One venue's readiness: certification, status, capacity."""

    venue_ready: bool
    venue_level: str
    venue_blockers: tuple[str, ...]
    venue_capacity: int
    venue_pitches: int


def venue_readiness(*, status: str, capacity: int | None, pitches: int,
                    surface: str | None, floodlights: bool, division_tier: int,
                    cert_expired: int = 0) -> VenueReadiness:
    """Judge one venue's readiness to host a division tier.

    Certification level is derived from stored facts through the
    venue ladder (floodlight lux is not stored, so floodlights
    count at the level-B threshold when present and zero when
    absent -- stated here rather than invented per venue).  A
    venue in maintenance or closed never hosts; expired
    certification documents block however good the pitch is.
    """
    from seasonline.venue_certification import VenueFacts, certify_venue

    _ready_bad(status not in ("active", "maintenance", "closed", "archived"),
               "venue_status", f"unknown venue status {status!r}")
    _ready_bad(capacity is not None and capacity < 0, "venue_capacity",
               "venue capacity must not be negative")
    _ready_bad(cert_expired < 0, "venue_cert_expired",
               "expired certificate count must not be negative")
    venue_surface = surface if surface in ("grass", "hybrid", "artificial",
                                           "hard") else "grass"
    venue_cert = certify_venue(VenueFacts(
        facts_capacity=capacity or 0,
        facts_floodlight_lux=200 if floodlights else 0,
        facts_surface=venue_surface, facts_pitches=pitches))
    venue_floor = {"A": 1, "B": 2, "C": 4, "D": 6, "E": 8}[venue_cert.certified_level]
    venue_blockers = tuple(blocker for blocker in (
        f"venue_status:{status}" if status != "active" else "",
        f"certification_level:{venue_cert.certified_level}_hosts_tier_"
        f"{venue_floor}_and_below" if division_tier < venue_floor else "",
        f"certification_expired:{cert_expired}" if cert_expired else "",
        "capacity_not_recorded" if capacity is None else "") if blocker)
    return VenueReadiness(
        venue_ready=not venue_blockers, venue_level=venue_cert.certified_level,
        venue_blockers=venue_blockers, venue_capacity=capacity or 0,
        venue_pitches=pitches)


def venue_readiness_board(repo: Repository, venue_id: int, *,
                          as_of: str, division_tier: int = 1, ) -> dict[str, object]:
    """Readiness of one stored venue, paperwork included.

    Expired certification documents are counted from the venue's
    own document rows at ``as_of`` -- a valid-status document past
    its expiry blocks exactly as the forecast board names it.
    """
    venue_row = repo.get("venue", venue_id)
    venue_day = parse_date(as_of, field="as_of")
    venue_expired = repo.store.scalar_int(
        "SELECT COUNT(*) FROM documents WHERE owner_type = 'venue'"
        " AND owner_id = ? AND status IN ('valid', 'expiring')"
        " AND expires_on IS NOT NULL AND expires_on < ?",
        (venue_id, venue_day.isoformat()))
    venue_verdict = venue_readiness(
        status=str(venue_row["status"]),
        capacity=(int(str(venue_row["capacity"]))
                  if venue_row["capacity"] is not None else None),
        pitches=int(str(venue_row["pitches"])),
        surface=(str(venue_row["surface"])
                 if venue_row["surface"] is not None else None),
        floodlights=bool(venue_row["floodlights"]),
        division_tier=division_tier, cert_expired=venue_expired)
    return {"venue_id": venue_id, "venue": venue_row["name"],
            "as_of": venue_day.isoformat(), "division_tier": division_tier,
            "ready": venue_verdict.venue_ready, "level": venue_verdict.venue_level,
            "capacity": venue_verdict.venue_capacity,
            "pitches": venue_verdict.venue_pitches,
            "expired_certificates": venue_expired,
            "blockers": list(venue_verdict.venue_blockers)}


class DivisionVenueRollup(NamedTuple):
    """Venue readiness across the grounds a division actually uses."""

    rollup_venues: int
    rollup_ready: int
    rollup_blocked: tuple[str, ...]
    rollup_total_capacity: int
    rollup_total_pitches: int
    rollup_blockers: tuple[str, ...]


def division_venue_rollup(venues: Sequence[tuple[str, VenueReadiness]],
                          ) -> DivisionVenueRollup:
    """Roll venue readiness up for one division's grounds.

    A division with no ready venue blocks outright -- fixtures
    have nowhere lawful to go -- while some ready venues with
    others blocked is reported without blocking, because the
    schedule can route around a closed ground.
    """
    rollup_blocked = tuple(sorted(
        rollup_name for rollup_name, rollup_verdict in venues
        if not rollup_verdict.venue_ready))
    rollup_ready_count = len(venues) - len(rollup_blocked)
    return DivisionVenueRollup(
        rollup_venues=len(venues), rollup_ready=rollup_ready_count,
        rollup_blocked=rollup_blocked,
        rollup_total_capacity=sum(verdict.venue_capacity for _name, verdict in venues
                                  if verdict.venue_ready),
        rollup_total_pitches=sum(verdict.venue_pitches for _name, verdict in venues
                                 if verdict.venue_ready),
        rollup_blockers=(("no_ready_venue",) if venues
                         and rollup_ready_count == 0 else ())
        + (("no_venues_recorded",) if not venues else ()))


def official_expiry_forecast(repo: Repository, *, as_of: str, ) -> dict[str, object]:
    """Licence expiry forecast for officials, grade beside expiry.

    Officials with no licence document at all are named -- the
    forecast over documents alone would miss them, and an
    unlicensed official is the first readiness failure.  Expired
    licences block by name through the shared forecast.
    """
    expiry_board = certification_forecast_board(
        repo, as_of=as_of, owner_type="official")
    expiry_officials = repo.store.query(
        "SELECT o.full_name, o.qualification_level FROM officials o"
        " WHERE o.status = 'active' AND NOT EXISTS ("
        " SELECT 1 FROM documents d WHERE d.owner_type = 'official'"
        " AND d.owner_id = o.id AND d.status IN ('valid', 'expiring'))"
        " ORDER BY o.full_name, o.id")
    expiry_unlicensed = [str(row["full_name"]) for row in expiry_officials]
    expiry_board_blockers = expiry_board["blockers"]
    expiry_blockers = (list(expiry_board_blockers)
                       if isinstance(expiry_board_blockers, list) else [])
    if expiry_unlicensed:
        expiry_blockers.append( f"officials_without_licence:{len(expiry_unlicensed)}")
    return {**expiry_board, "unlicensed_officials": expiry_unlicensed,
            "blockers": expiry_blockers}


def division_venue_rollup_board(repo: Repository, division_id: int, *,
                                as_of: str) -> dict[str, object]:
    """Venue readiness rollup over a division's home grounds.

    Grounds are the distinct home venues of the division's teams;
    each is judged at the division's tier with its expired
    paperwork counted, then rolled up: no ready venue blocks,
    some ready venues route the schedule around the rest.
    """
    rollup_division = repo.get("division", division_id)
    rollup_venue_rows = repo.store.query(
        "SELECT DISTINCT v.id, v.name FROM venues v"
        " JOIN teams t ON t.home_venue_id = v.id"
        " WHERE t.division_id = ? ORDER BY v.name, v.id", (division_id,))
    rollup_venues = []
    for rollup_row in rollup_venue_rows:
        rollup_board = venue_readiness_board(
            repo, int(str(rollup_row["id"])), as_of=as_of,
            division_tier=int(str(rollup_division["tier"])))
        rollup_board_blockers = rollup_board["blockers"]
        rollup_blockers_list = (list(rollup_board_blockers)
                                if isinstance(rollup_board_blockers, list)
                                else [])
        rollup_venues.append((str(rollup_row["name"]), VenueReadiness(
            venue_ready=bool(rollup_board["ready"]),
            venue_level=str(rollup_board["level"]),
            venue_blockers=tuple(
                str(blocker) for blocker in rollup_blockers_list),
            venue_capacity=int(str(rollup_board["capacity"])),
            venue_pitches=int(str(rollup_board["pitches"])))))
    rollup_verdict = division_venue_rollup(tuple(rollup_venues))
    return {"division_id": division_id, "division": rollup_division["name"],
            "tier": rollup_division["tier"], "as_of": as_of,
            "venues": rollup_verdict.rollup_venues,
            "ready_venues": rollup_verdict.rollup_ready,
            "blocked_venues": list(rollup_verdict.rollup_blocked),
            "ready_capacity": rollup_verdict.rollup_total_capacity,
            "ready_pitches": rollup_verdict.rollup_total_pitches,
            "blockers": list(rollup_verdict.rollup_blockers),
            "grounds": [{"venue": name, "ready": verdict.venue_ready,
                         "level": verdict.venue_level,
                         "blockers": list(verdict.venue_blockers)}
                        for name, verdict in rollup_venues]}


class DivisionReadiness(NamedTuple):
    """Venue and official readiness judged together for a division."""

    division_ready: bool
    division_score_bp: int
    division_blockers: tuple[str, ...]


def division_readiness(venue_rollup: DivisionVenueRollup,
                       coverage: GradeCoverage) -> DivisionReadiness:
    """Combine venue rollup and official coverage into one verdict.

    Score is ready venues plus eligible officials as basis points
    of venues plus demand, capped at full marks; readiness needs
    both sides clear -- a ready ground with no qualified official
    hosts nothing, and qualified officials with no ready ground
    officiate nothing.
    """
    division_blockers = tuple(
        [f"venue:{blocker}" for blocker in venue_rollup.rollup_blockers]
        + [f"official:{blocker}" for blocker in coverage.coverage_blockers])
    division_demand = coverage.coverage_eligible + coverage.coverage_shortfall
    division_numerator = venue_rollup.rollup_ready + coverage.coverage_eligible
    division_denominator = venue_rollup.rollup_venues + division_demand
    return DivisionReadiness(
        division_ready=not division_blockers,
        division_score_bp=min(
            basis_points_of(division_numerator, division_denominator), 10000),
        division_blockers=division_blockers)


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
