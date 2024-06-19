"""Live venue adapters: pitch rotation over stored fixtures."""

from __future__ import annotations

from datetime import datetime, timedelta

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURES_WITH_DIVISION
from seasonline.timeutil import parse_date, parse_time
from seasonline.venue_certification import (
    VenueFacts,
    certify_venue,
    hosting_verdict,
)
from seasonline.venue_planning import (
    PitchState,
    assign_fixtures_to_pitches,
    booking_price,
    check_attendance,
    segregation_split,
)


def venue_pitch_plan(repo: Repository, venue_id: int, *,
                     week_start: str,
                     fixture_minutes: tuple[int, ...],
                     weekly_cap: int) -> dict[str, object]:
    """Assign proposed fixtures to a venue's pitches by stored wear.

    Wear is occupancy minutes (division match plus turnaround) from
    played or forfeited fixtures at the venue before ``week_start``;
    matches this week counts scheduled, confirmed, played and
    forfeited fixtures inside the seven days from ``week_start``.
    Fixtures stored on a pitch beyond the venue's pitch count are
    listed as pitch_issues and excluded from both tallies rather than
    silently widening the venue.  The rotation engine refuses when
    the weekly cap leaves too few slots.
    """
    availability_venue = repo.get("venue", venue_id)
    start = parse_date(week_start, field="week_start")
    week_end = start + timedelta(days=7)
    pitch_count = int(availability_venue["pitches"])
    pitch_rows = repo.store.query("SELECT f.id, f.pitch, f.scheduled_on, f.status,"
        " d.match_minutes + d.turnaround_minutes AS occupancy"
        + FIXTURES_WITH_DIVISION +
        " WHERE f.venue_id = ?"
        " AND f.status IN ('scheduled', 'confirmed', 'played',"
        "                  'forfeited')"
        " ORDER BY f.scheduled_on, f.id", (venue_id,))
    wear = {pitch: 0 for pitch in range(1, pitch_count + 1)}
    weekly = {pitch: 0 for pitch in range(1, pitch_count + 1)}
    pitch_issues: list[str] = []
    for row in pitch_rows:
        pitch = int(row["pitch"])
        if pitch > pitch_count:
            pitch_issues.append(f"pitch_beyond_venue:{row['id']}:{pitch}")
        if pitch <= pitch_count:
            played_on = parse_date(str(row["scheduled_on"]),
                                   field="scheduled_on")
            if row["status"] in ("played", "forfeited") and played_on < start:
                wear[pitch] += int(row["occupancy"])
            if start <= played_on < week_end:
                weekly[pitch] += 1
    plan = assign_fixtures_to_pitches(
        tuple(PitchState(pitch, wear[pitch], weekly[pitch])
              for pitch in range(1, pitch_count + 1)),
        fixture_minutes, weekly_cap)
    return {"venue_id": venue_id, "venue": availability_venue["name"],
            "week_start": week_start, "weekly_cap": weekly_cap,
            "issues": pitch_issues,
            "pitches": [{"pitch": pitch, "wear_minutes": wear[pitch],
                         "matches_this_week": weekly[pitch]}
                        for pitch in range(1, pitch_count + 1)],
            "assignments": [{"fixture_index": index, "pitch": pitch,
                             "minutes": fixture_minutes[index]}
                            for index, pitch in plan.assignments],
            "resulting_wear": [list(pair)
                               for pair in plan.resulting_wear],
            "matches_after": [list(pair) for pair in plan.matches_after],
            "wear_imbalance_minutes": plan.wear_imbalance_minutes}


def venue_booking_quote(repo: Repository, venue_id: int, *,
                        starts_on: str, starts_at: str, minutes: int,
                        pitch_count: int, base_hourly_cents: int,
                        peak_hourly_cents: int,
                        floodlight_hourly_cents: int = 0,
                        floodlights_requested: bool = False) -> dict[str, object]:
    """Price a pitch booking at a stored venue; writes nothing.

    Rates are caller-supplied tariff facts the store does not hold;
    pitch count and floodlight availability come from the venue row,
    so quoting more pitches than exist, or floodlights the venue
    lacks, refuses instead of pricing a fantasy booking.  Peak and
    floodlight blocks follow the planning engine's published windows.
    """
    load_venue = repo.get("venue", venue_id)
    if pitch_count > int(load_venue["pitches"]):
        raise RefusalError("pitch_count_exceeds_venue",
            f"venue has {load_venue['pitches']} pitches, "
            f"quote asks for {pitch_count}")
    starts = datetime.combine(
        parse_date(starts_on, field="starts_on"),
        parse_time(starts_at, field="starts_at"))
    price = booking_price(
        starts, minutes, pitch_count, base_hourly_cents,
        peak_hourly_cents, floodlight_hourly_cents,
        floodlights_requested=floodlights_requested,
        floodlights_available=bool(load_venue["floodlights"]))
    return {"venue_id": venue_id, "venue": load_venue["name"],
            "starts_on": starts_on, "starts_at": starts_at,
            "minutes": minutes, "pitch_count": pitch_count,
            "peak_blocks": price.peak_blocks,
            "off_peak_blocks": price.off_peak_blocks,
            "pitch_subtotal_cents": price.pitch_subtotal_cents,
            "floodlight_cents": price.floodlight_cents,
            "discount_basis_points": price.discount_basis_points,
            "discount_cents": price.discount_cents,
            "total_cents": price.total_cents}


def venue_capacity_plan(repo: Repository, venue_id: int, *,
                        safety_bp: int, standing_bp: int,
                        buffer_bp: int, away_bp: int,
                        expected_attendance: int | None = None) -> dict[str, object]:
    """Segregation split for a stored venue capacity.

    The capacity comes from the venue row; a venue with no recorded
    capacity refuses rather than planning around an invented crowd.
    Ratios are caller policy in basis points and floor in the
    engine's published order so places sum exactly.  An expected
    attendance beyond sellable places refuses with the overage.
    """
    audit_venue = repo.get("venue", venue_id)
    capacity = audit_venue["capacity"]
    if capacity is None:
        raise RefusalError("capacity_unknown",
                           f"venue {audit_venue['name']} has no capacity")
    split = segregation_split(int(capacity), safety_bp, standing_bp,
                              buffer_bp, away_bp)
    headroom = None
    if expected_attendance is not None:
        headroom = check_attendance(expected_attendance, split)
    return {"venue_id": venue_id, "venue": audit_venue["name"],
            "capacity": int(capacity),
            "safe_capacity": split.safe_capacity,
            "standing_places": split.standing_places,
            "seated_places": split.seated_places,
            "buffer_places": split.buffer_places,
            "sellable_places": split.sellable_places,
            "home_places": split.home_places,
            "away_places": split.away_places,
            "expected_attendance": expected_attendance,
            "headroom": headroom}


def venue_certification(repo: Repository, venue_id: int, *, as_of: str,
                        division_tier: int = 1, floodlight_lux: int = 0,
                        changing_rooms: int = 2, safety_bp: int = 9000,
                        expected_attendance: int | None = None,
                        ) -> dict[str, object]:  # certification board
    """Certification and hosting verdict for a stored venue.

    Capacity, surface and pitches come from the venue row; floodlight
    lux and changing rooms are caller-supplied inspection facts the
    store does not hold (the row records only that floodlights
    exist).  A venue with no recorded capacity or surface refuses
    rather than certifying around invented facts.  ``as_of`` is
    validated and echoed; certification itself is dateless until an
    inspection verdict is supplied to the hosting engine.
    """
    certification_day = parse_date(as_of, field="as_of")
    certifying_venue = repo.get("venue", venue_id)
    if certifying_venue["capacity"] is None:
        raise RefusalError("venue_capacity_unknown",
                           f"venue {certifying_venue['name']} lacks a capacity")
    if not certifying_venue["surface"]:
        raise RefusalError("surface_unknown",
                           f"venue {certifying_venue['name']} has no surface")
    certification = certify_venue(VenueFacts(
        facts_capacity=int(certifying_venue["capacity"]),
        facts_floodlight_lux=floodlight_lux,
        facts_surface=str(certifying_venue["surface"]).strip().lower(),
        facts_pitches=int(certifying_venue["pitches"]),
        facts_changing_rooms=changing_rooms))
    hosting = hosting_verdict(
        certification, division_tier=division_tier, safety_bp=safety_bp,
        expected_attendance=expected_attendance)
    return {"venue_id": venue_id, "venue": certifying_venue["name"],
            "as_of": certification_day.isoformat(), "division_tier": division_tier,
            "certified_level": certification.certified_level,
            "next_level": certification.certified_next_level,
            "next_level_blockers": list(certification.certified_next_blockers),
            "capacity": certification.certified_capacity,
            "safe_capacity": hosting.hosting_safe_capacity,
            "derated_places": hosting.hosting_derated_places,
            "highest_hostable_tier": hosting.hosting_highest_tier,
            "hosting_eligible": hosting.hosting_eligible,
            "hosting_blockers": list(hosting.hosting_blockers)}
