"""Multi-competition planning engines: cup alongside league.

Pure functions over caller-supplied fixture slots.  A team playing a
league and a cup at once is judged on the combined calendar, never on
either competition alone: congestion counts every slot inside a
rolling window, rest violations span competition boundaries, and a
cup week displaces the league rounds it collides with.  Dates are
explicit, shares are basis points floored once, and malformed input
is a typed refusal rather than a silently repaired calendar.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _cup_bad
from seasonline.money import basis_points_of


class CupFixtureSlot(NamedTuple):
    """One dated fixture for one team in one named competition."""

    slot_team_id: int
    slot_competition: str
    slot_on: date


class CongestionLine(NamedTuple):
    """Combined-calendar load for one team over the judged slots."""

    congested_team_id: int
    congested_total: int
    congested_cup_total: int
    busiest_window_start: date
    busiest_window_count: int
    busiest_window_competitions: tuple[str, ...]
    windows_over_limit: int
    congestion_basis_points: int
    congestion_verdict: str


def _checked_slots(slots: Sequence[CupFixtureSlot]) -> tuple[CupFixtureSlot, ...]:
    """Slots in date order, refusing blanks and exact duplicates.

    The same team cannot play the same competition twice on one date;
    two competitions on one date is exactly the congestion this
    module exists to surface, so that shape stays legal.
    """
    _cup_bad(not slots, "cup_slots_empty", "at least one fixture slot is required")
    _cup_bad(any(slot.slot_team_id < 1 for slot in slots), "cup_slot_team",
             "fixture slot team id must be positive")
    _cup_bad(any(not slot.slot_competition.strip() for slot in slots),
             "cup_slot_competition", "fixture slot competition must be named")
    keys = [(slot.slot_team_id, slot.slot_competition, slot.slot_on) for slot in slots]
    _cup_bad(len(set(keys)) != len(keys), "cup_slot_duplicate",
             "a team plays one competition at most once per date")
    return tuple(sorted(slots, key=lambda slot: (slot.slot_team_id, slot.slot_on,
                                                 slot.slot_competition)))


def congestion_profile(slots: Sequence[CupFixtureSlot], *, window_days: int = 14,
                       max_fixtures: int = 4,
                       cup_competition: str = "cup") -> tuple[CongestionLine, ...]:
    """Busiest rolling window per team across every competition.

    A window is ``window_days`` consecutive dates starting on a
    fixture date; only fixture-anchored windows are judged, because
    sliding the start to a rest day can never add a fixture.  The
    verdict is ``overloaded`` when the busiest window beats
    ``max_fixtures``, ``at_limit`` when it exactly meets it, and
    ``clear`` below it.  ``congestion_basis_points`` is the busiest
    count as a share of the limit, so 10000bp is exactly at limit
    and anything above it is overload by that margin.
    """
    _cup_bad(not 1 <= window_days <= 62, "cup_window_days",
             "congestion window must lie in 1..62 days")
    _cup_bad(not 1 <= max_fixtures <= 31, "cup_window_limit",
             "window fixture limit must lie in 1..31")
    _cup_bad(not cup_competition.strip(), "cup_competition_blank",
             "cup competition name must be non-blank")
    ordered = _checked_slots(slots)
    lines: list[CongestionLine] = []
    team_ids = sorted({slot.slot_team_id for slot in ordered})
    for congested_id in team_ids:
        mine = [slot for slot in ordered if slot.slot_team_id == congested_id]
        best_start = mine[0].slot_on
        best_count = 0
        best_competitions: tuple[str, ...] = ()
        over_limit = 0
        for anchor in mine:
            horizon = anchor.slot_on + timedelta(days=window_days - 1)
            inside = [slot for slot in mine if anchor.slot_on <= slot.slot_on <= horizon]
            over_limit += 1 if len(inside) > max_fixtures else 0
            if len(inside) > best_count:
                best_start, best_count = anchor.slot_on, len(inside)
                best_competitions = tuple(sorted({slot.slot_competition
                                                  for slot in inside}))
        verdict = ("overloaded" if best_count > max_fixtures
                   else "at_limit" if best_count == max_fixtures else "clear")
        lines.append(CongestionLine(
            congested_team_id=congested_id, congested_total=len(mine),
            congested_cup_total=sum(1 for slot in mine
                                    if slot.slot_competition == cup_competition),
            busiest_window_start=best_start, busiest_window_count=best_count,
            busiest_window_competitions=best_competitions,
            windows_over_limit=over_limit,
            congestion_basis_points=basis_points_of(best_count, max_fixtures),
            congestion_verdict=verdict))
    return tuple(sorted(lines, key=lambda line: (-line.busiest_window_count,
                                                 line.congested_team_id)))


_REST_NAMES = frozenset({
    "DisplacementLine", "DisplacementPair", "RestSummary", "RestViolation",
    "cup_displacement", "displacement_lines", "rest_summaries",
    "rest_violations",
})


def __getattr__(name: str) -> object:
    """Rest names re-exported lazily: ``cup_rest`` imports this module
    for the slot types, so an eager re-export would be circular."""
    if name in _REST_NAMES:
        from seasonline import cup_rest

        return getattr(cup_rest, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
