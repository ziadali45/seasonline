"""Official double-duty across competitions: same official, many calendars.

An official appointed in the league on Saturday and the cup on
Sunday is judged on the combined duty list, exactly as a club is
judged on the combined fixture calendar.  Pure functions over
caller-supplied duty slots; a repeated identical duty refuses,
while two competitions on one date is the double-duty this module
exists to surface and stays legal input.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _duty_bad


class DutySlot(NamedTuple):
    """One dated appointment for one official in one competition."""

    duty_official_id: int
    duty_competition: str
    duty_on: date
    duty_role: str = "referee"


class DoubleDutyLine(NamedTuple):
    """Combined-duty roll-up for one official over the judged slots."""

    double_official_id: int
    double_duties: int
    double_competitions: tuple[str, ...]
    double_same_day: int
    double_cross_competition_days: int
    double_rest_breaches: int
    double_busiest_week: date
    double_busiest_week_duties: int
    double_verdict: str


def _checked_duties(duties: Sequence[DutySlot]) -> tuple[DutySlot, ...]:
    """Duties in official/date order, refusing blanks and duplicates."""
    _duty_bad(not duties, "duty_slots_empty", "at least one duty slot is required")
    _duty_bad(any(slot.duty_official_id < 1 for slot in duties),
              "duty_official", "duty official id must be positive")
    _duty_bad(any(not slot.duty_competition.strip() for slot in duties),
              "duty_competition", "duty competition must be named")
    _duty_bad(any(not slot.duty_role.strip() for slot in duties),
              "duty_role", "duty role must be named")
    duty_keys = [(slot.duty_official_id, slot.duty_competition,
                  slot.duty_on, slot.duty_role) for slot in duties]
    _duty_bad(len(set(duty_keys)) != len(duty_keys), "duty_duplicate",
              "an official holds one role per competition per date")
    return tuple(sorted(duties, key=lambda slot: (slot.duty_official_id, slot.duty_on,
                                                  slot.duty_competition, slot.duty_role)))


def double_duty_lines(duties: Sequence[DutySlot], *, min_rest_days: int = 1,
                      max_per_week: int = 3) -> tuple[DoubleDutyLine, ...]:
    """Double-duty verdict per official across every competition.

    A same-day count is dates holding two-plus duties; a
    cross-competition day is one of those spanning two-plus
    competitions.  A rest breach is consecutive duties no more
    than ``min_rest_days`` apart, the same gap rule clubs are
    judged by.  The verdict is ``overloaded`` when the busiest
    Monday-start week beats ``max_per_week`` or any
    cross-competition day occurs, ``stretched`` on a rest breach
    or a week exactly at the cap, and ``clear`` otherwise.  Rows
    sort worst verdict first, then most duties, then official.
    """
    _duty_bad(not 0 <= min_rest_days <= 14, "duty_rest_minimum",
              "minimum duty rest must lie in 0..14 days")
    _duty_bad(not 1 <= max_per_week <= 14, "duty_week_cap", "weekly duty cap must lie in 1..14")
    duty_ordered = _checked_duties(duties)
    duty_lines: list[DoubleDutyLine] = []
    for duty_official in sorted({slot.duty_official_id
                                 for slot in duty_ordered}):
        duty_mine = [slot for slot in duty_ordered
                     if slot.duty_official_id == duty_official]
        duty_by_day: dict[date, list[DutySlot]] = {}
        duty_by_week: dict[date, int] = {}
        for duty_slot in duty_mine:
            duty_by_day.setdefault(duty_slot.duty_on, []).append(duty_slot)
            duty_monday = duty_slot.duty_on - timedelta(days=duty_slot.duty_on.weekday())
            duty_by_week[duty_monday] = duty_by_week.get(duty_monday, 0) + 1
        duty_same_day = sum(1 for day in duty_by_day.values() if len(day) > 1)
        duty_cross_days = sum(1 for day in duty_by_day.values()
            if len({slot.duty_competition for slot in day}) > 1)
        duty_breaches = sum(1 for earlier, later in pairwise(duty_mine)
            if (later.duty_on - earlier.duty_on).days <= min_rest_days)
        duty_busiest_week, duty_busiest = max(
            duty_by_week.items(), key=lambda item: (item[1], -item[0].toordinal()))
        duty_verdict = ("overloaded" if duty_busiest > max_per_week
                        or duty_cross_days
                        else "stretched" if duty_breaches
                        or duty_busiest == max_per_week else "clear")
        duty_lines.append(DoubleDutyLine(
            double_official_id=duty_official, double_duties=len(duty_mine),
            double_competitions=tuple(sorted({slot.duty_competition for slot in duty_mine})),
            double_same_day=duty_same_day, double_cross_competition_days=duty_cross_days,
            double_rest_breaches=duty_breaches, double_busiest_week=duty_busiest_week,
            double_busiest_week_duties=duty_busiest, double_verdict=duty_verdict))
    duty_rank = {"overloaded": 0, "stretched": 1, "clear": 2}
    return tuple(sorted(duty_lines, key=lambda row: (
        duty_rank[row.double_verdict], -row.double_duties, row.double_official_id)))


class DutyWeekLine(NamedTuple):
    """One official's duties inside one Monday-start week."""

    dutyweek_official_id: int
    dutyweek_week_start: date
    dutyweek_duties: int
    dutyweek_competitions: tuple[str, ...]
    dutyweek_same_day: int
    dutyweek_verdict: str


def duty_week_lines(duties: Sequence[DutySlot], *,
                    max_per_week: int = 3) -> tuple[DutyWeekLine, ...]:
    """Weekly duty load per official across competitions.

    A week is ``overloaded`` above ``max_per_week`` duties,
    ``at_cap`` exactly on it, ``busy`` under it when duties span
    two-plus competitions or share a date, and ``clear``
    otherwise -- the same verdict ladder clubs are judged by on
    the weekly load board, so both calendars read alike.  Rows
    sort by week, then heaviest load, then official.
    """
    _duty_bad(not 1 <= max_per_week <= 14, "duty_week_cap", "weekly duty cap must lie in 1..14")
    dutyweek_ordered = _checked_duties(duties)
    dutyweek_buckets: dict[tuple[int, date], list[DutySlot]] = {}
    for dutyweek_slot in dutyweek_ordered:
        dutyweek_monday = dutyweek_slot.duty_on - timedelta(days=dutyweek_slot.duty_on.weekday())
        dutyweek_buckets.setdefault((dutyweek_slot.duty_official_id, dutyweek_monday),
            []).append(dutyweek_slot)
    dutyweek_lines: list[DutyWeekLine] = []
    for (dutyweek_official, dutyweek_monday), dutyweek_week in \
            dutyweek_buckets.items():
        dutyweek_competitions = tuple(sorted({slot.duty_competition for slot in dutyweek_week}))
        dutyweek_days = [slot.duty_on for slot in dutyweek_week]
        dutyweek_same_day = sum(1 for dutyweek_day in set(dutyweek_days)
            if dutyweek_days.count(dutyweek_day) > 1)
        dutyweek_total = len(dutyweek_week)
        dutyweek_verdict = ("overloaded" if dutyweek_total > max_per_week
            else "at_cap" if dutyweek_total == max_per_week
            else "busy" if len(dutyweek_competitions) > 1
            or dutyweek_same_day else "clear")
        dutyweek_lines.append(DutyWeekLine(dutyweek_official_id=dutyweek_official,
            dutyweek_week_start=dutyweek_monday, dutyweek_duties=dutyweek_total,
            dutyweek_competitions=dutyweek_competitions, dutyweek_same_day=dutyweek_same_day,
            dutyweek_verdict=dutyweek_verdict))
    return tuple(sorted(dutyweek_lines, key=lambda row: (
        row.dutyweek_week_start, -row.dutyweek_duties, row.dutyweek_official_id)))


class DutySummary(NamedTuple):
    """Season-level official duty across competitions."""

    dutysummary_officials: int
    dutysummary_duties: int
    dutysummary_competitions: tuple[str, ...]
    dutysummary_overloaded: int
    dutysummary_stretched: int
    dutysummary_same_day: int
    dutysummary_cross_days: int
    dutysummary_rest_breaches: int
    dutysummary_worst_official_id: int
    dutysummary_verdict: str


def duty_summary(duties: Sequence[DutySlot], *, min_rest_days: int = 1,
                 max_per_week: int = 3) -> DutySummary:
    """One-line official-duty verdict over the combined calendar.

    The verdict is ``overloaded`` when any official is, ``stretched``
    when any official is stretched or any cross-competition day
    occurs, and ``clear`` otherwise.  The worst official is the
    first double-duty line, whose sort already ranks verdict,
    duties and id, so the summary names the same official the
    board puts first.
    """
    dutysummary_lines = double_duty_lines(
        duties, min_rest_days=min_rest_days, max_per_week=max_per_week)
    dutysummary_overloaded = sum(
        1 for row in dutysummary_lines
        if row.double_verdict == "overloaded")
    dutysummary_stretched = sum(
        1 for row in dutysummary_lines
        if row.double_verdict == "stretched")
    dutysummary_cross = sum(row.double_cross_competition_days
                            for row in dutysummary_lines)
    dutysummary_verdict = (
        "overloaded" if dutysummary_overloaded
        else "stretched" if dutysummary_stretched or dutysummary_cross
        else "clear")
    return DutySummary(
        dutysummary_officials=len(dutysummary_lines),
        dutysummary_duties=sum(row.double_duties
                               for row in dutysummary_lines),
        dutysummary_competitions=tuple(sorted(
            {competition for row in dutysummary_lines
             for competition in row.double_competitions})),
        dutysummary_overloaded=dutysummary_overloaded,
        dutysummary_stretched=dutysummary_stretched,
        dutysummary_same_day=sum(row.double_same_day
                                 for row in dutysummary_lines),
        dutysummary_cross_days=dutysummary_cross,
        dutysummary_rest_breaches=sum(row.double_rest_breaches
                                      for row in dutysummary_lines),
        dutysummary_worst_official_id=dutysummary_lines[0].double_official_id,
        dutysummary_verdict=dutysummary_verdict)


class RoleLoadLine(NamedTuple):
    """Duty load for one appointment role across competitions."""

    roleload_role: str
    roleload_duties: int
    roleload_officials: int
    roleload_competitions: tuple[str, ...]
    roleload_same_day: int
    roleload_share_basis_points: int
    roleload_verdict: str


def role_load_lines(duties: Sequence[DutySlot]) -> tuple[RoleLoadLine, ...]:
    """Which roles carry the combined-calendar load.

    Share is basis points of all judged duties.  Same-day counts
    official-dates holding two-plus duties in this role.  The
    verdict is ``concentrated`` when one role holds over half
    the duties, ``shared`` when it spans two-plus competitions,
    and ``narrow`` otherwise -- a referee pool stretched across
    league and cup reads differently from assistants in one
    competition.  Rows sort largest share first, then role.
    """
    from seasonline.money import basis_points_of

    roleload_ordered = _checked_duties(duties)
    roleload_lines: list[RoleLoadLine] = []
    for roleload_role in sorted({slot.duty_role
                                 for slot in roleload_ordered}):
        roleload_mine = [slot for slot in roleload_ordered
                         if slot.duty_role == roleload_role]
        roleload_days: dict[tuple[int, date], int] = {}
        for roleload_slot in roleload_mine:
            roleload_key = (roleload_slot.duty_official_id,
                            roleload_slot.duty_on)
            roleload_days[roleload_key] = roleload_days.get(
                roleload_key, 0) + 1
        roleload_share = basis_points_of(len(roleload_mine),
                                         len(roleload_ordered))
        roleload_competitions = tuple(sorted(
            {slot.duty_competition for slot in roleload_mine}))
        roleload_verdict = (
            "concentrated" if roleload_share > 5_000
            else "shared" if len(roleload_competitions) > 1 else "narrow")
        roleload_lines.append(RoleLoadLine(
            roleload_role=roleload_role, roleload_duties=len(roleload_mine),
            roleload_officials=len({slot.duty_official_id
                                    for slot in roleload_mine}),
            roleload_competitions=roleload_competitions,
            roleload_same_day=sum(1 for count in roleload_days.values()
                                  if count > 1),
            roleload_share_basis_points=roleload_share,
            roleload_verdict=roleload_verdict))
    return tuple(sorted(roleload_lines, key=lambda row: (
        -row.roleload_share_basis_points, row.roleload_role)))


class OfficialRestLine(NamedTuple):
    """Rest profile between one official's consecutive duties."""

    restline_official_id: int
    restline_duties: int
    restline_minimum_gap_days: int
    restline_mean_gap_basis_points: int
    restline_breaches: int
    restline_cross_competition_breaches: int
    restline_verdict: str


def official_rest_lines(duties: Sequence[DutySlot], *,
                        min_rest_days: int = 2
                        ) -> tuple[OfficialRestLine, ...]:
    """How much rest each official actually gets between duties.

    Mean gap is basis points of a week.  A breach is a gap at
    or under the rest minimum, matching the double-duty rule;
    cross-competition breaches are named separately because
    league-to-cup turnarounds are where officials get squeezed
    unseen by either competition alone.  The verdict is
    ``squeezed`` with any cross-competition breach, ``tight``
    with only same-competition breaches, and ``rested``
    otherwise.  Rows sort most breaches first, then official.
    """
    from itertools import pairwise

    from seasonline.money import basis_points_of

    _duty_bad(not 0 <= min_rest_days <= 14, "restline_minimum",
              "minimum rest must lie in 0..14 days")
    restline_ordered = _checked_duties(duties)
    restline_lines: list[OfficialRestLine] = []
    for restline_official_id in sorted(
            {slot.duty_official_id for slot in restline_ordered}):
        restline_mine = [slot for slot in restline_ordered
                         if slot.duty_official_id == restline_official_id]
        restline_gaps = [(later.duty_on - earlier.duty_on).days
                         for earlier, later in pairwise(restline_mine)]
        restline_breaches = sum(1 for gap in restline_gaps
                                if gap <= min_rest_days)
        restline_cross = sum(
            1 for earlier, later in pairwise(restline_mine)
            if (later.duty_on - earlier.duty_on).days <= min_rest_days
            and earlier.duty_competition != later.duty_competition)
        restline_verdict = ("squeezed" if restline_cross
                            else "tight" if restline_breaches
                            else "rested")
        restline_lines.append(OfficialRestLine(
            restline_official_id=restline_official_id,
            restline_duties=len(restline_mine),
            restline_minimum_gap_days=min(restline_gaps, default=0),
            restline_mean_gap_basis_points=basis_points_of(
                sum(restline_gaps), len(restline_gaps) * 7)
            if restline_gaps else 0,
            restline_breaches=restline_breaches,
            restline_cross_competition_breaches=restline_cross,
            restline_verdict=restline_verdict))
    return tuple(sorted(restline_lines, key=lambda row: (
        -row.restline_breaches, row.restline_official_id)))
