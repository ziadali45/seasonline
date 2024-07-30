"""Official travel and rest judgement between appointments.

Split from ``scheduling_followthrough``: venue sharing stays
there, while whether an official can travel between appointments
and rest enough -- exact ceiling travel minutes, daily cap,
minimum rest -- lives here.  Pure assessor first, then the
repository adapter gathers stored appointments;
``scheduling_followthrough`` re-exports these names.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _officials_dc
from datetime import timedelta
from typing import NamedTuple

from seasonline.errors import require_input, require_positive
from seasonline.repository import Repository
from seasonline.timeutil import minutes_of, parse_date, parse_time
from seasonline.verdicts import BlockerVerdict


class OfficialAppointment(NamedTuple):
    """One appointment an official must travel to and rest from."""

    fixture_id: int  # appointed fixture the official travels to
    scheduled_on: str  # official appointment scheduled on
    kickoff_at: str
    duration_minutes: int
    travel_km: int


class TravelLeg(NamedTuple):
    """Travel and rest judgement for one appointment in sequence."""

    fixture_id: int  # appointment this travel leg judges
    travel_minutes: int
    gap_minutes: int | None
    blockers: tuple[str, ...]


@_officials_dc(frozen=True, slots=True)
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
