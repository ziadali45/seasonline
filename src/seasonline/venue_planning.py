"""Venue planning: pitch rotation, booking prices, maintenance, capacity, hours.
Caller-supplied dates/naive local times; exact cents; half-open windows.
"""
from datetime import date, datetime, time, timedelta
from typing import NamedTuple

from seasonline.errors import InputError

_DISCOUNT_BY_PITCHES = ((3, 1000), (2, 500))

class PitchState(NamedTuple):
    pitch_id: int
    wear_minutes: int
    matches_this_week: int
class RotationPlan(NamedTuple):
    assignments: tuple[tuple[int, int], ...]
    resulting_wear: tuple[tuple[int, int], ...]
    matches_after: tuple[tuple[int, int], ...]
    wear_imbalance_minutes: int
class RestVerdict(NamedTuple):
    allowed: bool
    reason: str
    earliest_on: date
    matches_remaining: int
    heavy_week: bool
class BookingPrice(NamedTuple):
    peak_blocks: int
    off_peak_blocks: int
    pitch_subtotal_cents: int
    floodlight_cents: int
    discount_basis_points: int
    discount_cents: int
    total_cents: int
class BusyWindow(NamedTuple):
    starts_at: datetime
    ends_at: datetime
    label: str
class CapacitySplit(NamedTuple):
    safe_capacity: int
    standing_places: int
    seated_places: int
    buffer_places: int
    sellable_places: int
    home_places: int
    away_places: int
class WindowVerdict(NamedTuple):
    occupied_from: datetime
    occupied_until: datetime
    within_opening_hours: bool
    minutes_before_open: int
    minutes_after_close: int
    needs_floodlights: bool
    floodlight_shortfall: bool
def _refuse(bad: bool, code: str, message: str) -> None:
    if bad:
        raise InputError(code, message)
def assign_fixtures_to_pitches(pitches: tuple[PitchState, ...],
                               fixture_minutes: tuple[int, ...], weekly_cap: int) -> RotationPlan:
    """Assign fixtures minimising wear imbalance under the weekly match cap.
    Longest first onto the least-worn pitch with a slot (ties: lowest id).
    """
    _refuse(weekly_cap <= 0, "invalid_weekly_cap", "cap must be positive")
    _refuse(not pitches, "no_pitches", "at least one pitch is required")
    ids = [pitch.pitch_id for pitch in pitches]
    _refuse(len(set(ids)) != len(ids), "duplicate_pitch_id", "pitch ids must be unique")
    for pitch in pitches:
        _refuse(pitch.pitch_id <= 0, "invalid_pitch_id", "pitch_id must be positive")
        _refuse(pitch.wear_minutes < 0, "negative_pitch_wear", "wear below zero")
        _refuse(pitch.matches_this_week < 0, "negative_week_matches", "matches below zero")
        _refuse(pitch.matches_this_week > weekly_cap, "pitch_over_weekly_cap",
                f"pitch {pitch.pitch_id} already over the weekly cap")
    _refuse(any(m <= 0 for m in fixture_minutes), "invalid_fixture_minutes", "minutes <= 0")
    free_slots = sum(weekly_cap - pitch.matches_this_week for pitch in pitches)
    _refuse(free_slots < len(fixture_minutes), "insufficient_pitch_slots",
            f"{len(fixture_minutes)} fixtures but only {free_slots} weekly slots")
    wear = {pitch.pitch_id: pitch.wear_minutes for pitch in pitches}
    played = {pitch.pitch_id: pitch.matches_this_week for pitch in pitches}
    placed: dict[int, int] = {}
    for index in sorted(range(len(fixture_minutes)), key=lambda i: (-fixture_minutes[i], i)):
        chosen = min((pid for pid in ids if played[pid] < weekly_cap),
                     key=lambda pid: (wear[pid], pid))
        placed[index] = chosen
        wear[chosen] += fixture_minutes[index]
        played[chosen] += 1
    ordered = sorted(ids)
    return RotationPlan(tuple((i, placed[i]) for i in range(len(fixture_minutes))),
                        tuple((pid, wear[pid]) for pid in ordered),
                        tuple((pid, played[pid]) for pid in ordered),
                        max(wear.values()) - min(wear.values()))
def pitch_rest_status(proposed_on: date, matches: int, weekly_cap: int,
                      week_minutes: int, heavy_threshold: int,
                      last_heavy_on: date | None, rest_days: int) -> RestVerdict:
    """Rest and weekly-cap gate for one pitch on a proposed day.
    Heavy = week minutes reaching the threshold (inclusive); then
    ``rest_days`` full days follow it (earliest heavy+rest+1).  At the
    cap, earliest is next Monday; the later constraint binds.
    """
    _refuse(rest_days < 0, "invalid_rest_days", "rest_days must not be negative")
    _refuse(heavy_threshold <= 0, "invalid_heavy_threshold", "threshold must be positive")
    _refuse(week_minutes < 0, "negative_week_minutes", "week minutes below zero")
    _refuse(matches < 0, "negative_rest_matches", "matches below zero")
    _refuse(weekly_cap <= 0, "rest_cap_not_positive", "cap must be positive")
    _refuse(matches > weekly_cap, "matches_over_weekly_cap", "already over cap")
    _refuse(last_heavy_on is not None and last_heavy_on > proposed_on,
            "proposed_before_heavy_use", "proposed day precedes the heavy day")
    heavy = week_minutes >= heavy_threshold
    _refuse(heavy and last_heavy_on is None, "heavy_use_without_date", "heavy day date needed")
    rest_until = last_heavy_on + timedelta(days=rest_days + 1) if heavy and last_heavy_on else None
    cap_until = (proposed_on + timedelta(days=7 - proposed_on.weekday())
                 if matches >= weekly_cap else None)
    earliest = max([proposed_on] + [d for d in (rest_until, cap_until) if d is not None])
    reason = ("available" if earliest == proposed_on else
              "weekly_cap_reached" if cap_until is not None and cap_until >= earliest
              else "resting_after_heavy_use")
    return RestVerdict(earliest == proposed_on, reason, earliest, weekly_cap - matches, heavy)
def _is_peak_block(block_start: datetime) -> bool:
    return 9 <= block_start.hour < 18 if block_start.weekday() >= 5 else 17 <= block_start.hour < 22
def booking_price(starts_at: datetime, minutes: int, pitch_count: int, base_hourly_cents: int,
                  peak_hourly_cents: int, floodlight_hourly_cents: int = 0,
                  floodlights_requested: bool = False,
                  floodlights_available: bool = False) -> BookingPrice:
    """Exact-cent booking price per 15-minute block, priced by block start.
    Peak weekday 17:00-22:00 / weekend 09:00-18:00, start inclusive, end
    exclusive; rates divide by four.  Floodlights add per block starting
    >=17:00 or <07:00; discount (500bp two pitches, 1000bp three-plus,
    floored) applies to the pitch subtotal only.
    """
    _refuse(minutes <= 0 or minutes % 15 != 0, "invalid_booking_minutes",
            "minutes must be a positive multiple of 15")
    _refuse(not 1 <= pitch_count <= 32, "invalid_pitch_count", "pitch_count outside 1..32")
    _refuse(base_hourly_cents < 0 or peak_hourly_cents < 0, "negative_booking_rate", "rate < 0")
    _refuse(peak_hourly_cents < base_hourly_cents, "peak_rate_below_base", "peak undercuts base")
    _refuse(floodlight_hourly_cents < 0, "negative_floodlight_rate", "floodlight rate below zero")
    rates = (base_hourly_cents, peak_hourly_cents, floodlight_hourly_cents)
    _refuse(any(rate % 4 != 0 for rate in rates), "hourly_rate_not_quarter_exact",
            "hourly rates must divide exactly into quarter hours")
    _refuse(floodlights_requested and not floodlights_available, "floodlights_unavailable",
            "floodlights requested but the venue has none")
    peak_blocks = flood_blocks = per_pitch_cents = 0
    for block in range(minutes // 15):
        block_start = starts_at + timedelta(minutes=15 * block)
        peak_blocks += _is_peak_block(block_start)
        per_pitch_cents += (peak_hourly_cents if _is_peak_block(block_start)
                            else base_hourly_cents) // 4
        flood_blocks += floodlights_requested and (block_start.hour >= 17
                                                   or block_start.hour < 7)
    subtotal = per_pitch_cents * pitch_count
    floodlight_cents = flood_blocks * (floodlight_hourly_cents // 4) * pitch_count
    discount_bp = next((bp for needed, bp in _DISCOUNT_BY_PITCHES if pitch_count >= needed), 0)
    discount_cents = subtotal * discount_bp // 10000
    return BookingPrice(peak_blocks, minutes // 15 - peak_blocks, subtotal, floodlight_cents,
                        discount_bp, discount_cents, subtotal - discount_cents + floodlight_cents)
def _check_busy(busy: tuple[BusyWindow, ...]) -> None:
    for window in busy:
        _refuse(window.ends_at <= window.starts_at, "invalid_busy_window",
                f"busy window {window.label!r} ends before it starts")
        _refuse(not window.label.strip(), "blank_busy_label", "busy label is blank")
def maintenance_conflicts(starts_at: datetime, minutes: int,
                          busy: tuple[BusyWindow, ...]) -> tuple[str, ...]:
    """Labels clashing with maintenance (half-open: touching is no clash).
    """
    _refuse(minutes <= 0, "invalid_maintenance_duration", "minutes must be positive")
    _check_busy(busy)
    ends_at = starts_at + timedelta(minutes=minutes)
    clashing = [w for w in busy if w.starts_at < ends_at and starts_at < w.ends_at]
    return tuple(w.label for w in sorted(clashing, key=lambda w: (w.starts_at, w.label)))
def earliest_maintenance_window(search_from: datetime, search_until: datetime, minutes: int,
                                busy_windows: tuple[BusyWindow, ...], opens_at: time,
                                closes_at: time) -> datetime:
    """Earliest maintenance start inside one day's hours, clash-free.
    Ending exactly at close/search_until is allowed; candidates jump
    past clashes or to the next opening, so the first fit is earliest.
    """
    _refuse(minutes <= 0, "invalid_maintenance_span", "minutes must be positive")
    _refuse(opens_at >= closes_at, "invalid_opening_hours", "opens must precede closes")
    _refuse(search_until < search_from, "search_window_inverted", "until precedes from")
    _check_busy(busy_windows)
    span = timedelta(minutes=minutes)
    candidate = search_from
    while candidate + span <= search_until:
        day_open = datetime.combine(candidate.date(), opens_at)
        if candidate < day_open:
            candidate = day_open
        elif candidate + span > datetime.combine(candidate.date(), closes_at):
            candidate = day_open + timedelta(days=1)
        if day_open <= candidate and \
                candidate + span <= datetime.combine(candidate.date(), closes_at):
            clash_ends = [w.ends_at for w in busy_windows
                          if w.starts_at < candidate + span and candidate < w.ends_at]
            if not clash_ends:
                return candidate
            candidate = max(clash_ends)
    raise InputError("no_maintenance_window", f"no {minutes}-minute window fits in search")
def segregation_split(capacity: int, safety_bp: int, standing_bp: int,
                      buffer_bp: int, away_bp: int) -> CapacitySplit:
    """Safety-capped capacity split with a segregation buffer withheld.
    Ratios floor in turn (safe; standing/buffer of safe; away of
    sellable; seated/home remainders) so places sum exactly.  Buffer
    <=9999bp; safe capacity flooring to zero is refused, not clamped.
    """
    _refuse(capacity <= 0, "invalid_capacity", "capacity must be positive")
    _refuse(not 1 <= safety_bp <= 10000, "invalid_safety_ratio", "safety bp outside 1..10000")
    _refuse(not 0 <= standing_bp <= 10000, "invalid_standing_ratio", "standing bp outside range")
    _refuse(not 0 <= buffer_bp <= 9999, "invalid_buffer_ratio", "buffer bp outside 0..9999")
    _refuse(not 0 <= away_bp <= 10000, "invalid_away_share", "away bp outside 0..10000")
    safe = capacity * safety_bp // 10000
    _refuse(safe == 0, "safe_capacity_zero", "safety ratio floors capacity to zero")
    standing = safe * standing_bp // 10000
    buffer_places = safe * buffer_bp // 10000
    sellable = safe - buffer_places
    away = sellable * away_bp // 10000
    return CapacitySplit(safe, standing, safe - standing, buffer_places, sellable,
                         sellable - away, away)
def check_attendance(expected: int, split: CapacitySplit) -> int:
    _refuse(expected < 0, "negative_expected_attendance", "expected below zero")
    _refuse(expected > split.sellable_places, "attendance_over_cap",
            f"expected {expected} exceeds sellable {split.sellable_places} "
            f"by {expected - split.sellable_places}")
    return split.sellable_places - expected
def fixture_window_verdict(kickoff: datetime, match_minutes: int, before_minutes: int,
                           after_minutes: int, opens_at: time, closes_at: time,
                           dusk_at: time, floodlights_available: bool) -> WindowVerdict:
    """Fixture-plus-turnaround occupancy against opening hours and dusk.
    Exactly at opening/closing is within hours; floodlights needed only
    if occupancy ends strictly after dusk (shortfall reported).
    """
    _refuse(match_minutes <= 0, "invalid_match_minutes", "match minutes must be positive")
    _refuse(before_minutes < 0 or after_minutes < 0, "invalid_turnaround", "turnaround below 0")
    _refuse(opens_at >= closes_at, "venue_hours_inverted", "opens must precede closes")
    occ_from = kickoff - timedelta(minutes=before_minutes)
    occ_until = kickoff + timedelta(minutes=match_minutes + after_minutes)
    open_moment = datetime.combine(kickoff.date(), opens_at)
    close_moment = datetime.combine(kickoff.date(), closes_at)
    before_open = int((open_moment - occ_from).total_seconds() // 60)
    after_close = int((occ_until - close_moment).total_seconds() // 60)
    needs_lights = occ_until > datetime.combine(kickoff.date(), dusk_at)
    within = occ_from >= open_moment and occ_until <= close_moment
    return WindowVerdict(occ_from, occ_until, within, max(0, before_open), max(0, after_close),
                         needs_lights, needs_lights and not floodlights_available)
