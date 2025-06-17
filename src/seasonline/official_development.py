"""Referee development pathway engines over stored appointment facts.

Observer marks are not stored rows, so progression is judged on
completed appointments, completed appointments an assessor also
covered (the observed matches), tiers covered and reliability.
A ready line is ready for a grade review, never promoted by
arithmetic alone, and the absent average mark is named instead
of invented.  Pure functions; adapters read the store into facts.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _dev_bad
from seasonline.money import basis_points_of

DEV_ROLES = ("referee", "assistant", "fourth-official", "assessor")
DEV_ASSIGNMENT_ROLES = ("referee", "assistant-1", "assistant-2", "fourth-official", "assessor")
DEV_STATUSES = ("active", "unavailable", "suspended", "retired", "archived")
DEV_ASSIGNMENT_STATUSES = ("offered", "confirmed", "declined", "completed", "no-show")


class DevAssignment(NamedTuple):
    """One stored appointment, assessor presence already resolved."""

    dev_fixture_id: int
    dev_on: date
    dev_division: str
    dev_tier: int
    dev_assignment_role: str
    dev_assignment_status: str
    dev_travel_km: int = 0
    dev_observed: bool = False
    dev_confirmed_on: date | None = None


class DevOfficialFact(NamedTuple):
    """One official and every season appointment the panel holds."""

    dev_official_id: int
    dev_name: str
    dev_role: str
    dev_grade: int
    dev_status: str
    dev_home_city: str | None = None
    dev_affiliated_club: str | None = None
    dev_assignments: tuple[DevAssignment, ...] = ()


def checked_officials(facts: Sequence[DevOfficialFact]) -> tuple[DevOfficialFact, ...]:
    """Officials in name order, refusing malformed panel facts.

    Duplicate officials or duplicate appointments would double
    count evidence downstream, so both refuse here rather than
    being deduped into a cleaner-looking pathway.
    """
    _dev_bad(not facts, "dev_officials_empty", "at least one official is required")
    _dev_bad(any(fact.dev_official_id < 1 for fact in facts), "dev_official_id",
             "development official id must be positive")
    _dev_bad(len({fact.dev_official_id for fact in facts}) != len(facts),
             "dev_official_duplicate", "development official ids must be unique")
    _dev_bad(any(not fact.dev_name.strip() for fact in facts), "dev_official_name",
             "development official must be named")
    _dev_bad(any(fact.dev_role not in DEV_ROLES for fact in facts), "dev_official_role",
             f"development official role must be one of {DEV_ROLES}")
    _dev_bad(any(not 1 <= fact.dev_grade <= 10 for fact in facts), "dev_official_grade",
             "development official grade must lie in 1..10")
    _dev_bad(any(fact.dev_status not in DEV_STATUSES for fact in facts),
             "dev_official_status", f"development official status must be one of {DEV_STATUSES}")
    for dev_fact in facts:
        _checked_assignments(dev_fact)
    return tuple(sorted(facts, key=lambda fact: (fact.dev_name, fact.dev_official_id)))


def _checked_assignments(fact: DevOfficialFact) -> None:
    """One official's appointments: unique fixtures, known vocabulary."""
    dev_seen = [row.dev_fixture_id for row in fact.dev_assignments]
    _dev_bad(any(fixture_id < 1 for fixture_id in dev_seen), "dev_fixture_id",
             "development fixture id must be positive")
    _dev_bad(len(set(dev_seen)) != len(dev_seen), "dev_assignment_duplicate",
             "one development appointment per fixture and official")
    _dev_bad(any(not row.dev_division.strip() for row in fact.dev_assignments),
             "dev_division_blank", "development division must be named")
    _dev_bad(any(not 1 <= row.dev_tier <= 20 for row in fact.dev_assignments),
             "dev_tier_range", "development division tier must lie in 1..20")
    _dev_bad(any(row.dev_assignment_role not in DEV_ASSIGNMENT_ROLES
                 for row in fact.dev_assignments), "dev_assignment_role",
             f"development assignment role must be one of {DEV_ASSIGNMENT_ROLES}")
    _dev_bad(any(row.dev_assignment_status not in DEV_ASSIGNMENT_STATUSES
                 for row in fact.dev_assignments), "dev_assignment_status",
             f"development assignment status must be one of {DEV_ASSIGNMENT_STATUSES}")
    _dev_bad(any(row.dev_travel_km < 0 for row in fact.dev_assignments),
             "dev_travel_negative", "development travel must not be negative")
    _dev_bad(any(row.dev_confirmed_on is not None and row.dev_confirmed_on > row.dev_on
                 for row in fact.dev_assignments), "dev_confirmed_after_fixture",
             "an appointment cannot be confirmed after its fixture")


def completed_rows(fact: DevOfficialFact) -> tuple[DevAssignment, ...]:
    """Completed appointments in date order, the evidence base."""
    return tuple(sorted((row for row in fact.dev_assignments
                         if row.dev_assignment_status == "completed"),
                        key=lambda row: (row.dev_on, row.dev_fixture_id)))

class ProgressionLine(NamedTuple):
    """Grade-review readiness for one official, blockers named."""

    prog_official_id: int
    prog_official: str
    prog_grade: int
    prog_next_grade: int | None
    prog_completed: int
    prog_required_completed: int
    prog_observed: int
    prog_required_observed: int
    prog_observed_share_bp: int
    prog_highest_tier: int | None
    prog_stretch_matches: int
    prog_average_mark_milli: None
    prog_verdict: str
    prog_blockers: tuple[str, ...]


def progression_lines(facts: Sequence[DevOfficialFact], *, min_completed: int = 10,
                      min_observed: int = 3) -> tuple[ProgressionLine, ...]:
    """Who is ready for a grade review, and what still blocks it.

    The completed bar rises with grade (``min_completed`` plus
    the grade itself) so a senior official is never waved
    through on a junior evidence base; observed matches are
    completed appointments an assessor also covered.  Stretch
    matches are completed appointments in divisions whose
    referee grade floor sits above the official's grade, the
    appointments that test the next level.  No-shows and a
    non-active status block outright; grade 10 has nowhere to
    progress and verdicts ``top_grade`` instead of ready.
    """
    _dev_bad(not 1 <= min_completed <= 200, "dev_min_completed",
             "minimum completed appointments must lie in 1..200")
    _dev_bad(not 0 <= min_observed <= 100, "dev_min_observed",
             "minimum observed appointments must lie in 0..100")
    prog_found: list[ProgressionLine] = []
    for prog_fact in checked_officials(facts):
        prog_done = completed_rows(prog_fact)
        prog_observed = sum(1 for row in prog_done if row.dev_observed)
        prog_required_done = min_completed + prog_fact.dev_grade
        prog_stretch = sum(1 for row in prog_done
                           if max(1, 6 - row.dev_tier) > prog_fact.dev_grade)
        prog_no_shows = sum(1 for row in prog_fact.dev_assignments
                            if row.dev_assignment_status == "no-show")
        prog_blockers = tuple(blocker for blocker in (
            f"official_not_active:{prog_fact.dev_status}"
            if prog_fact.dev_status != "active" else "",
            f"completed:{len(prog_done)}/{prog_required_done}"
            if len(prog_done) < prog_required_done else "",
            f"observed:{prog_observed}/{min_observed}"
            if prog_observed < min_observed else "",
            f"no_shows:{prog_no_shows}" if prog_no_shows else "") if blocker)
        prog_verdict = ("top_grade" if prog_fact.dev_grade >= 10
                        else "ready_for_review" if not prog_blockers
                        else "blocked" if prog_fact.dev_status != "active" or prog_no_shows
                        else "developing")
        prog_found.append(ProgressionLine(
            prog_official_id=prog_fact.dev_official_id, prog_official=prog_fact.dev_name,
            prog_grade=prog_fact.dev_grade,
            prog_next_grade=prog_fact.dev_grade + 1 if prog_fact.dev_grade < 10 else None,
            prog_completed=len(prog_done), prog_required_completed=prog_required_done,
            prog_observed=prog_observed, prog_required_observed=min_observed,
            prog_observed_share_bp=basis_points_of(prog_observed, len(prog_done)),
            prog_highest_tier=min((row.dev_tier for row in prog_done), default=None),
            prog_stretch_matches=prog_stretch, prog_average_mark_milli=None,
            prog_verdict=prog_verdict, prog_blockers=prog_blockers))
    prog_rank = {"ready_for_review": 0, "developing": 1, "blocked": 2, "top_grade": 3}
    return tuple(sorted(prog_found, key=lambda row: (prog_rank[row.prog_verdict],
                                                     -row.prog_completed, row.prog_official)))


class FatigueLine(NamedTuple):
    """Appointment load and rest pressure for one official."""

    fat_official_id: int
    fat_official: str
    fat_duties: int
    fat_busiest_window: int
    fat_busiest_starts_on: date | None
    fat_travel_km: int
    fat_rest_breaches: int
    fat_shortest_gap_days: int | None
    fat_weekend_share_bp: int
    fat_verdict: str
    fat_blockers: tuple[str, ...]


def fatigue_lines(facts: Sequence[DevOfficialFact], *, as_of: date,
                  window_days: int = 28, max_in_window: int = 6,
                  min_rest_days: int = 1) -> tuple[FatigueLine, ...]:
    """Panel fatigue from confirmed and completed duties to ``as_of``.

    Offered, declined and no-show appointments are not duties
    and never load an official.  The busiest rolling
    ``window_days`` span is the load that matters; rest
    breaches count consecutive duties closer than
    ``min_rest_days`` clear days between them, and travel is
    the stored kilometres over the same duties.  Above the
    window cap, or with two rest breaches, an official is
    ``fatigued``; on the cap or with one breach, ``stretched``.
    """
    _dev_bad(not 1 <= window_days <= 92, "dev_fatigue_window",
             "fatigue window must lie in 1..92 days")
    _dev_bad(not 1 <= max_in_window <= 31, "dev_fatigue_cap",
             "fatigue window cap must lie in 1..31 duties")
    _dev_bad(not 0 <= min_rest_days <= 14, "dev_fatigue_rest",
             "fatigue rest rule must lie in 0..14 days")
    fat_found: list[FatigueLine] = []
    for fat_fact in checked_officials(facts):
        fat_duties = tuple(sorted((row for row in fat_fact.dev_assignments
            if row.dev_assignment_status in ("confirmed", "completed")
            and row.dev_on <= as_of), key=lambda row: (row.dev_on, row.dev_fixture_id)))
        fat_days = [row.dev_on for row in fat_duties]
        fat_busiest = max(((sum(1 for day in fat_days
                                 if 0 <= (day - start).days < window_days), start)
                           for start in fat_days), default=(0, None))
        fat_gaps = [(later - earlier).days - 1
                    for earlier, later in pairwise(fat_days)]
        fat_breaches = sum(1 for gap in fat_gaps if gap < min_rest_days)
        fat_blockers = tuple(blocker for blocker in (
            f"busiest_window:{fat_busiest[0]}/{max_in_window}"
            if fat_busiest[0] > max_in_window else "",
            f"rest_breaches:{fat_breaches}" if fat_breaches else "") if blocker)
        fat_verdict = ("fatigued" if fat_busiest[0] > max_in_window or fat_breaches >= 2
                       else "stretched" if fat_busiest[0] == max_in_window or fat_breaches
                       else "clear")  # fatigue verdict
        fat_found.append(FatigueLine(fat_official_id=fat_fact.dev_official_id,
            fat_official=fat_fact.dev_name, fat_duties=len(fat_duties),
            fat_busiest_window=fat_busiest[0], fat_busiest_starts_on=fat_busiest[1],
            fat_travel_km=sum(row.dev_travel_km for row in fat_duties),
            fat_rest_breaches=fat_breaches,
            fat_shortest_gap_days=min(fat_gaps, default=None),
            fat_weekend_share_bp=basis_points_of(
                sum(1 for day in fat_days if day.weekday() >= 5), len(fat_days)),
            fat_verdict=fat_verdict, fat_blockers=fat_blockers))
    fat_rank = {"fatigued": 0, "stretched": 1, "clear": 2}
    return tuple(sorted(fat_found, key=lambda row: (fat_rank[row.fat_verdict],
                                                    -row.fat_busiest_window, row.fat_official)))
