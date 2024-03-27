"""Scheduling follow-through: venue sharing, travel, postponements.

The calendar exists; this module judges what happens when venues are
shared between divisions, officials travel between appointments, and
a postponement knocks on into rest, pitches and people.  Pure values
in, exact verdicts out -- the domain adapter gathers stored rows and
only writes when a plan is applied.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import NamedTuple

from seasonline.errors import require_input, require_positive
from seasonline.repository import Repository
from seasonline.timeutil import minutes_of, parse_date, parse_time
from seasonline.verdicts import BlockerVerdict


class DayFixture(NamedTuple):
    """One fixture wanting a pitch on the shared day."""

    fixture_id: int
    division_id: int
    kickoff_at: str
    duration_minutes: int
    pitch: int | None = None


class BookingWindow(NamedTuple):
    """A non-fixture booking already holding one pitch."""

    pitch: int
    starts_at: str
    ends_at: str
    label: str


class PitchAssignment(NamedTuple):
    """Where one fixture landed, or why it could not."""

    fixture_id: int
    pitch: int | None
    reason: str


@dataclass(frozen=True, slots=True)
class VenueSharingPlan(BlockerVerdict):
    """Greedy pitch plan for one venue day across divisions."""

    assignments: tuple[PitchAssignment, ...]
    pitch_minutes: tuple[tuple[int, int], ...]
    divisions_sharing: tuple[int, ...]
    unplaced_fixture_ids: tuple[int, ...]


def assess_venue_sharing(
        *, pitches: int, fixtures: Iterable[DayFixture],
        bookings: Iterable[BookingWindow],
        turnaround_minutes: int) -> VenueSharingPlan:
    """Place one day's fixtures onto a venue's pitches.

    Fixtures already carrying a pitch keep it and block that pitch
    for their window plus turnaround; the rest go greedily by
    kickoff onto the least-used pitch free for the whole window.
    A fixture no pitch can hold is reported unplaced with its
    reason rather than squeezed in -- sharing a venue never means
    double-booking it quietly.
    """
    require_positive(pitches, "venue_pitches",
                     f"pitches must be positive, got {pitches}")
    require_input(turnaround_minutes >= 0, "turnaround_minutes",
                  "turnaround must not be negative")
    busy: dict[int, list[tuple[int, int]]] = {
        pitch_number: [] for pitch_number in range(1, pitches + 1)}
    for booking in bookings:
        require_input(1 <= booking.pitch <= pitches, "booking_pitch",
                      f"booking pitch {booking.pitch} outside 1..{pitches}")
        busy[booking.pitch].append((
            minutes_of(parse_time(booking.starts_at, field="starts_at")),
            minutes_of(parse_time(booking.ends_at, field="ends_at"))))
    ordered_fixtures = sorted(
        fixtures, key=lambda row: (row.kickoff_at, row.fixture_id))
    plan_assignments: list[PitchAssignment] = []
    used_minutes: dict[int, int] = {pitch_number: 0 for pitch_number in busy}
    sharing_divisions: set[int] = set()
    unplaced: list[int] = []
    sharing_blockers: list[str] = []

    def reject_fixture(day_fixture: DayFixture, reason: str) -> None:
        plan_assignments.append(PitchAssignment(
            day_fixture.fixture_id, None, reason))
        unplaced.append(day_fixture.fixture_id)
        sharing_blockers.append(f"{reason}:{day_fixture.fixture_id}")

    def pitch_free(pitch_number: int, start: int, end: int) -> bool:
        return all(end + turnaround_minutes <= busy_start
                   or busy_end + turnaround_minutes <= start
                   for busy_start, busy_end in busy[pitch_number])

    for day_fixture in ordered_fixtures:
        require_positive(day_fixture.duration_minutes, "fixture_duration",
                         "fixture duration must be positive")
        kickoff = minutes_of(parse_time(day_fixture.kickoff_at,
                                        field="kickoff_at"))
        window_end = kickoff + day_fixture.duration_minutes
        if day_fixture.pitch is not None:
            chosen_pitch = day_fixture.pitch
            if not 1 <= chosen_pitch <= pitches:
                reject_fixture(day_fixture, "pitch_out_of_range")
                continue
            if not pitch_free(chosen_pitch, kickoff, window_end):
                reject_fixture(day_fixture, "pitch_conflict")
                continue
            placement_reason = "already_assigned"
        else:
            free_pitches = [pitch_number for pitch_number in busy
                            if pitch_free(pitch_number, kickoff, window_end)]
            if not free_pitches:
                reject_fixture(day_fixture, "no_pitch_free")
                continue
            chosen_pitch = min(free_pitches,
                               key=lambda number: (used_minutes[number], number))
            placement_reason = "placed"
        busy[chosen_pitch].append((kickoff, window_end))
        used_minutes[chosen_pitch] += day_fixture.duration_minutes
        sharing_divisions.add(day_fixture.division_id)
        plan_assignments.append(PitchAssignment(
            day_fixture.fixture_id, chosen_pitch, placement_reason))
    return VenueSharingPlan(
        assignments=tuple(plan_assignments),
        pitch_minutes=tuple(sorted(used_minutes.items())),
        divisions_sharing=tuple(sorted(sharing_divisions)),
        unplaced_fixture_ids=tuple(unplaced),
        blockers=tuple(sharing_blockers))


def venue_sharing_plan(
        repo: Repository, venue_id: int, *, on: str,
        turnaround_minutes: int = 30) -> dict[str, object]:
    """Pitch plan for one venue on one day, across every division.

    Stored fixtures keep their pitch; confirmed bookings hold theirs;
    the plan names any fixture the day cannot actually hold, the
    minutes each pitch carries, and which divisions are sharing the
    venue -- the three facts a secretary needs before promising the
    ground to another competition.
    """
    venue_row = repo.get("venue", venue_id)
    sharing_day = parse_date(on, field="on")
    sharing_fixtures = repo.store.query(
        "SELECT f.id AS fixture_id, f.division_id, f.kickoff_at, f.pitch,"
        " d.match_minutes AS duration_minutes, d.name AS division_name"
        " FROM fixtures f JOIN divisions d ON d.id = f.division_id"
        " WHERE f.venue_id = ? AND f.scheduled_on = ?"
        " AND f.status IN ('scheduled','confirmed','played','forfeited')"
        " ORDER BY f.kickoff_at, f.id",
        (venue_id, sharing_day.isoformat()))
    booking_rows = repo.store.query(
        "SELECT pitch, starts_at, ends_at, purpose FROM venue_bookings"
        " WHERE venue_id = ? AND booked_on = ? AND status = 'confirmed'"
        " ORDER BY starts_at, id",
        (venue_id, sharing_day.isoformat()))
    plan = assess_venue_sharing(
        pitches=int(venue_row["pitches"] or 1),
        fixtures=[DayFixture(int(row["fixture_id"]), int(row["division_id"]),
                             str(row["kickoff_at"]),
                             int(row["duration_minutes"]),
                             int(row["pitch"]) if row["pitch"] else None)
                  for row in sharing_fixtures],
        bookings=[BookingWindow(int(row["pitch"]), str(row["starts_at"]),
                                str(row["ends_at"]),
                                str(row["purpose"] or "booking"))
                  for row in booking_rows],
        turnaround_minutes=turnaround_minutes)
    division_names = {int(row["division_id"]): str(row["division_name"])
                      for row in sharing_fixtures}
    return {
        "venue_id": venue_id, "venue": venue_row["name"],
        "on": sharing_day.isoformat(),
        "pitches": int(venue_row["pitches"] or 1),
        "turnaround_minutes": turnaround_minutes,
        "assignments": [row._asdict() for row in plan.assignments],
        "pitch_minutes": [{"pitch": pitch_number, "minutes": minutes}
                          for pitch_number, minutes in plan.pitch_minutes],
        "divisions_sharing": [
            {"division_id": division_id,
             "division": division_names.get(division_id)}
            for division_id in plan.divisions_sharing],
        "unplaced_fixture_ids": list(plan.unplaced_fixture_ids),
        "blockers": list(plan.blockers),
    }


class OfficialAppointment(NamedTuple):
    """One appointment an official must travel to and rest from."""

    fixture_id: int
    scheduled_on: str
    kickoff_at: str
    duration_minutes: int
    travel_km: int


class TravelLeg(NamedTuple):
    """Travel and rest judgement for one appointment in sequence."""

    fixture_id: int
    travel_minutes: int
    gap_minutes: int | None
    blockers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OfficialTravelRest(BlockerVerdict):
    """Travel, gap, daily-cap and rest judgement for one official."""

    legs: tuple[TravelLeg, ...]
    total_travel_km: int
    total_travel_minutes: int
    busiest_day: str | None
    busiest_day_matches: int


def assess_official_travel_rest(
        appointments: Iterable[OfficialAppointment], *,
        max_travel_km: int, speed_kmh: int = 60,
        min_rest_hours: int = 12,
        daily_cap: int = 2) -> OfficialTravelRest:
    """Judge whether an official can travel and rest between matches.

    Travel time is exact ceiling minutes at ``speed_kmh`` -- a
    61-minute journey never rounds down to fit a 60-minute gap.
    Consecutive appointments need the travel time plus turnaround
    inside the gap; appointments on later days need ``min_rest_hours``
    between the previous finish and the next kickoff; more than
    ``daily_cap`` matches in a day blocks the excess appointments.
    """
    require_positive(speed_kmh, "travel_speed", "speed must be positive")
    require_input(max_travel_km >= 0, "max_travel_km",
                  "max travel must not be negative")
    require_input(min_rest_hours >= 0, "min_rest_hours",
                  "minimum rest must not be negative")
    require_positive(daily_cap, "daily_cap", "daily cap must be positive")
    ordered_appointments = sorted(
        appointments,
        key=lambda row: (row.scheduled_on, row.kickoff_at, row.fixture_id))
    travel_legs: list[TravelLeg] = []
    all_blockers: list[str] = []
    day_counts: dict[str, int] = {}
    previous_finish: tuple[str, int] | None = None
    for appointment in ordered_appointments:
        require_positive(appointment.duration_minutes, "fixture_duration",
                         "fixture duration must be positive")
        require_input(appointment.travel_km >= 0, "travel_km",
                      "travel distance must not be negative")
        appointment_day = parse_date(appointment.scheduled_on,
                                     field="scheduled_on")
        kickoff = minutes_of(parse_time(appointment.kickoff_at,
                                        field="kickoff_at"))
        travel_minutes = -(-appointment.travel_km * 60 // speed_kmh)
        leg_blockers: list[str] = []

        def add_leg_blocker(blocker_text: str,
                            target: list[str] = leg_blockers) -> None:
            target.append(blocker_text)

        if appointment.travel_km > max_travel_km:
            add_leg_blocker(
                f"travel_exceeds_max:{appointment.travel_km}>{max_travel_km}")
        gap_minutes: int | None = None
        if previous_finish is not None:
            previous_day, previous_end = previous_finish
            day_gap = (appointment_day - parse_date(previous_day)).days
            gap_minutes = day_gap * 1440 + kickoff - previous_end
            if day_gap == 0 and gap_minutes < travel_minutes:
                add_leg_blocker(
                    f"insufficient_gap:{gap_minutes}<{travel_minutes}")
            if day_gap > 0 and gap_minutes < min_rest_hours * 60:
                add_leg_blocker(
                    f"rest_shortfall:{gap_minutes}<{min_rest_hours * 60}")
        day_key = appointment_day.isoformat()
        day_counts[day_key] = day_counts.get(day_key, 0) + 1
        if day_counts[day_key] > daily_cap:
            add_leg_blocker(f"daily_cap:{day_counts[day_key]}>{daily_cap}")
        travel_legs.append(TravelLeg(
            appointment.fixture_id, travel_minutes, gap_minutes,
            tuple(leg_blockers)))
        all_blockers.extend(
            f"{blocker}:fixture{appointment.fixture_id}"
            for blocker in leg_blockers)
        previous_finish = (day_key, kickoff + appointment.duration_minutes)
    busiest = max(day_counts.items(), key=lambda item: (item[1], item[0]),
                  default=(None, 0))
    return OfficialTravelRest(
        legs=tuple(travel_legs),
        total_travel_km=sum(row.travel_km for row in ordered_appointments),
        total_travel_minutes=sum(leg.travel_minutes for leg in travel_legs),
        busiest_day=busiest[0], busiest_day_matches=busiest[1],
        blockers=tuple(all_blockers))


def official_travel_rest(
        repo: Repository, official_id: int, *, on: str,
        window_days: int = 7) -> dict[str, object]:
    """Travel and rest judgement for an official's coming window.

    The window opens the day before ``on`` so last night's finish
    counts against this morning's kickoff, and runs ``window_days``
    forward.  The official's own ``max_travel_km`` is the cap; an
    official with none recorded is uncapped rather than capped at
    zero, which would block every journey they are asked to make.
    """
    official_row = repo.get("official", official_id)
    window_start = parse_date(on, field="on")
    require_positive(window_days, "window_days",
                     "window days must be positive")
    first_day = (window_start - timedelta(days=1)).isoformat()
    last_day = (window_start + timedelta(days=window_days)).isoformat()
    assignment_rows = repo.store.query(
        "SELECT a.fixture_id, a.travel_km, f.scheduled_on, f.kickoff_at,"
        " d.match_minutes AS duration_minutes"
        " FROM official_assignments a"
        " JOIN fixtures f ON f.id = a.fixture_id"
        " JOIN divisions d ON d.id = f.division_id"
        " WHERE a.official_id = ?"
        " AND a.status IN ('offered','confirmed','completed')"
        " AND f.scheduled_on >= ? AND f.scheduled_on <= ?"
        " ORDER BY f.scheduled_on, f.kickoff_at, a.id",
        (official_id, first_day, last_day))
    recorded_cap = official_row["max_travel_km"]
    verdict = assess_official_travel_rest(
        [OfficialAppointment(int(row["fixture_id"]),
                             str(row["scheduled_on"]), str(row["kickoff_at"]),
                             int(row["duration_minutes"]),
                             int(row["travel_km"] or 0))
         for row in assignment_rows],
        max_travel_km=int(recorded_cap) if recorded_cap is not None else 10**9)
    return {
        "official_id": official_id, "official": official_row["full_name"],
        "home_city": official_row["home_city"], "on": window_start.isoformat(),
        "window_days": window_days,
        "max_travel_km": recorded_cap,
        "legs": [leg._asdict() for leg in verdict.legs],
        "total_travel_km": verdict.total_travel_km,
        "total_travel_minutes": verdict.total_travel_minutes,
        "busiest_day": verdict.busiest_day,
        "busiest_day_matches": verdict.busiest_day_matches,
        "blockers": list(verdict.blockers), "ok": verdict.ok,
    }


class KnockOnFixture(NamedTuple):
    """A fixture near a postponed one, as stored."""

    fixture_id: int
    division_id: int
    home_team_id: int
    away_team_id: int
    venue_id: int | None
    pitch: int | None
    scheduled_on: str
    official_ids: tuple[int, ...] = ()


class KnockOn(NamedTuple):
    """One neighbouring fixture a postponement touches, with reasons."""

    fixture_id: int
    reasons: tuple[str, ...]
    days_apart: int


@dataclass(frozen=True, slots=True)
class PostponementKnockOns(BlockerVerdict):
    """Who a postponement touches: fixtures, teams, officials, venues."""

    fixture_id: int
    knock_ons: tuple[KnockOn, ...]
    notify_team_ids: tuple[int, ...]
    notify_official_ids: tuple[int, ...]
    notify_venue_ids: tuple[int, ...]


def assess_postponement_knockons(
        postponed: KnockOnFixture, neighbours: Iterable[KnockOnFixture],
        *, rest_days: int) -> PostponementKnockOns:
    """Judge which neighbouring fixtures a postponement knocks on into.

    A neighbour is touched when either side plays again inside the
    rest window, when it holds the same venue pitch on the same day,
    or when an appointed official is shared.  Notification lists are
    the union over the postponed fixture and every touched neighbour,
    so nobody learns about the move from the fixture list.
    """
    require_input(rest_days >= 0, "rest_days", "rest days must not be negative")
    postponed_day = parse_date(postponed.scheduled_on, field="scheduled_on")
    postponed_teams = {postponed.home_team_id, postponed.away_team_id}
    knock_ons: list[KnockOn] = []
    notify_teams = set(postponed_teams)
    notify_officials = set(postponed.official_ids)
    notify_venues = {postponed.venue_id} if postponed.venue_id else set()
    for neighbour in neighbours:
        if neighbour.fixture_id == postponed.fixture_id:
            continue
        neighbour_day = parse_date(neighbour.scheduled_on,
                                   field="scheduled_on")
        days_apart = abs((neighbour_day - postponed_day).days)
        reasons: list[str] = []
        shared_teams = postponed_teams & {neighbour.home_team_id,
                                          neighbour.away_team_id}
        if shared_teams and days_apart <= rest_days:
            reasons.append("same_team_rest")
        if (neighbour_day == postponed_day
                and neighbour.venue_id is not None
                and neighbour.venue_id == postponed.venue_id
                and neighbour.pitch == postponed.pitch):
            reasons.append("same_venue_pitch")
        if set(neighbour.official_ids) & set(postponed.official_ids):
            reasons.append("same_official")
        if reasons:
            knock_ons.append(KnockOn(neighbour.fixture_id, tuple(reasons),
                                     days_apart))
            notify_teams.update((neighbour.home_team_id,
                                 neighbour.away_team_id))
            notify_officials.update(neighbour.official_ids)
            if neighbour.venue_id:
                notify_venues.add(neighbour.venue_id)
    return PostponementKnockOns(
        fixture_id=postponed.fixture_id,
        knock_ons=tuple(sorted(knock_ons, key=lambda row: row.fixture_id)),
        notify_team_ids=tuple(sorted(notify_teams)),
        notify_official_ids=tuple(sorted(notify_officials)),
        notify_venue_ids=tuple(sorted(notify_venues)))


class RebookCandidate(NamedTuple):
    """One candidate slot for a postponed fixture, conflicts counted."""

    scheduled_on: str
    kickoff_at: str
    venue_id: int
    pitch: int
    conflicts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RebookRanking(BlockerVerdict):
    """Candidate slots ranked feasible-first, then least disruptive."""

    ranked: tuple[RebookCandidate, ...]
    feasible_count: int
    best: RebookCandidate | None


def rank_rebook_candidates(
        postponed: KnockOnFixture,
        candidates: Iterable[RebookCandidate]) -> RebookRanking:
    """Rank rebooking slots for a postponed fixture.

    Feasible slots (no conflicts) always outrank conflicted ones;
    inside each group the least shift from the original date wins,
    then earliest kickoff, venue and pitch -- a deterministic order
    the secretary can explain, never a score nobody can reproduce.
    """
    original_day = parse_date(postponed.scheduled_on, field="scheduled_on")

    def candidate_key(candidate: RebookCandidate) -> tuple:
        candidate_day = parse_date(candidate.scheduled_on,
                                   field="scheduled_on")
        return (bool(candidate.conflicts), len(candidate.conflicts),
                abs((candidate_day - original_day).days),
                candidate.scheduled_on, candidate.kickoff_at,
                candidate.venue_id, candidate.pitch)

    ranked = tuple(sorted(candidates, key=candidate_key))
    feasible = [row for row in ranked if not row.conflicts]
    return RebookRanking(ranked=ranked, feasible_count=len(feasible),
                         best=feasible[0] if feasible else None,
                         blockers=() if feasible else ("no_feasible_slot",))
