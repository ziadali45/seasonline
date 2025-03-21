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
