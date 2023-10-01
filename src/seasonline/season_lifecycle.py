"""Season lifecycle phases: the one spelling of where a season stands.

A season moves setup -> registration -> fixtures -> play -> playoffs ->
awards -> complete -> archive, one guarded step at a time.  Stored status
names predate the phase vocabulary (``draft`` is setup, ``active`` is play,
``archived`` is archive); this module is the only translation between the
two, so domain code reasons in phases and persistence keeps its names.
Early archive from setup/registration abandons a season that never ran;
every other skip or regression is a typed refusal, never a silent repair.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from seasonline.errors import InputError

PHASES = ("setup", "registration", "fixtures", "play", "playoffs",
          "awards", "complete", "archive")

STATUS_OF_PHASE = {
    "setup": "draft", "registration": "registration", "fixtures": "fixtures",
    "play": "active", "playoffs": "playoffs", "awards": "awards",
    "complete": "complete", "archive": "archived",
}
PHASE_OF_STATUS = {status: phase for phase, status in STATUS_OF_PHASE.items()}

# Phases from which a season that never ran may be archived directly.
EARLY_ARCHIVE_FROM = ("setup", "registration")
# Phases in which fixtures may be created or moved.
SCHEDULING_PHASES = ("fixtures", "play", "playoffs")
# Phases in which results may be recorded.
PLAYING_PHASES = ("play", "playoffs")


def phase_index(phase: str) -> int:
    """Position of ``phase`` in the lifecycle; unknown names refuse."""
    if phase not in STATUS_OF_PHASE:
        raise InputError("season_phase_unknown",
                         f"unknown season phase {phase!r}; expected one of {PHASES}")
    return PHASES.index(phase)


def phase_of_status(status: str) -> str:
    """Phase name for a stored season status."""
    phase = PHASE_OF_STATUS.get(status)
    if phase is None:
        raise InputError("season_status_unknown", f"unknown season status {status!r}")
    return phase


def status_of_phase(phase: str) -> str:
    """Stored status name for ``phase`` (validates the phase first)."""
    phase_index(phase)
    return STATUS_OF_PHASE[phase]


def next_phase(phase: str) -> str | None:
    """The single phase after ``phase``, or None at archive."""
    index = phase_index(phase)
    return PHASES[index + 1] if index + 1 < len(PHASES) else None


def allowed_targets(phase: str) -> tuple[str, ...]:
    """Phases reachable from ``phase`` in one guarded move."""
    following = next_phase(phase)
    targets = (following,) if following is not None else ()
    if phase == "play":  # a season without playoffs goes straight to awards
        targets = (*targets, "awards")
    if phase in EARLY_ARCHIVE_FROM:
        targets = (*targets, "archive")
    return targets


def classify_move(current: str, target: str) -> str:
    """Classify a proposed move: advance, early-archive, same, regress, skip.

    Callers turn regress/skip/same into typed refusals with distinct codes;
    classification itself is pure so the guard table is testable as data.
    """
    here, there = phase_index(current), phase_index(target)
    if there == here:
        return "same"
    if target == "archive" and current in EARLY_ARCHIVE_FROM:
        return "early-archive"
    if (current, target) == ("play", "awards"):
        return "advance"
    if there < here:
        return "regress"
    return "advance" if there == here + 1 else "skip"


def phase_at_least(phase: str, floor: str) -> bool:
    """True when ``phase`` is ``floor`` or later in the lifecycle."""
    return phase_index(phase) >= phase_index(floor)


def phase_before(phase: str, ceiling: str) -> bool:
    """True when ``phase`` sits strictly before ``ceiling``."""
    return phase_index(phase) < phase_index(ceiling)



@dataclass(frozen=True, slots=True)  # counted season state guards reason over
class SeasonFacts:
    """Counts gathered in batch by the domain layer; guards stay pure."""

    divisions: int = 0  # divisions declared for the season
    short_divisions: int = 0  # divisions with fewer than two active teams
    pending_registrations: int = 0  # registrations awaiting a decision
    fixtures_total: int = 0  # live fixtures across every division
    divisions_without_fixtures: int = 0  # divisions with no live fixture
    fixtures_without_venue: int = 0  # live fixtures with no venue assigned
    unsettled_fixtures: int = 0  # scheduled/confirmed/postponed fixtures
    brackets_total: int = 0  # playoff brackets declared
    brackets_open: int = 0  # brackets not complete or archived
    awards_open: int = 0  # awards nominated or shortlisted, not decided
    open_cases: int = 0  # discipline cases not decided or dismissed
    open_balance_cents: int = 0  # unsettled invoice balance, integer cents
    active_suspensions: int = 0  # suspensions still being served
    played_fixtures: int = 0  # fixtures played or forfeited


@dataclass(frozen=True, slots=True)  # the season's own calendar anchors
class SeasonDates:
    """Explicit season dates; guard comparisons never read a clock."""

    starts_on: date  # first playing day of the season
    ends_on: date  # last playing day of the season
    registration_opens_on: date  # first day registrations are accepted
    registration_closes_on: date  # last day registrations are accepted


def _archive_blockers(facts: SeasonFacts) -> list[str]:
    """Archive refuses while discipline, money or play is still open."""
    checks = (
        (facts.open_cases, "open_discipline_cases"),
        (facts.open_balance_cents, "unsettled_fees_cents"),
        (facts.active_suspensions, "active_suspensions"),
        (facts.unsettled_fixtures, "unsettled_fixtures"),
        (facts.pending_registrations, "pending_registrations"),
        (facts.awards_open, "undecided_awards"),
        (facts.brackets_open, "open_brackets"),
    )
    return [f"{code}:{count}" for count, code in checks if count > 0]


def blockers_for(target: str, facts: SeasonFacts, dates: SeasonDates,
                 as_of: date) -> tuple[str, ...]:
    """Every reason ``target`` cannot open yet, as stable ``code:count`` rows.

    An empty tuple means the guard passes.  Blockers accumulate rather than
    failing fast, so an operator sees the whole list in one refusal.
    """
    phase_index(target)
    found: list[str] = []
    if target == "registration":
        if dates.registration_opens_on > dates.registration_closes_on:
            found.append("registration_window_inverted")
        if dates.registration_closes_on > dates.starts_on:
            found.append("registration_closes_after_start")
        if as_of > dates.registration_closes_on:
            found.append(f"registration_already_closed:{dates.registration_closes_on}")
        if facts.divisions == 0:
            found.append("no_divisions")
    elif target == "fixtures":
        if facts.divisions == 0:
            found.append("no_divisions")
        if facts.short_divisions:
            found.append(f"divisions_short_of_teams:{facts.short_divisions}")
        if facts.pending_registrations:
            found.append(f"pending_registrations:{facts.pending_registrations}")
    elif target == "play":
        if facts.fixtures_total == 0:
            found.append("no_fixtures_published")
        if facts.divisions_without_fixtures:
            found.append(
                f"divisions_without_fixtures:{facts.divisions_without_fixtures}")
        if facts.fixtures_without_venue:
            found.append(f"fixtures_without_venue:{facts.fixtures_without_venue}")
        if as_of < dates.starts_on:
            found.append(f"season_not_started:{dates.starts_on}")
    elif target == "playoffs":
        if facts.unsettled_fixtures:
            found.append(f"unsettled_fixtures:{facts.unsettled_fixtures}")
        if facts.brackets_total == 0:
            found.append("no_bracket_declared")
        if facts.played_fixtures == 0:
            found.append("no_fixtures_played")
    elif target == "awards":
        if facts.unsettled_fixtures:
            found.append(f"unsettled_fixtures:{facts.unsettled_fixtures}")
        if facts.brackets_open:
            found.append(f"open_brackets:{facts.brackets_open}")
    elif target == "complete":
        if facts.awards_open:
            found.append(f"undecided_awards:{facts.awards_open}")
        if facts.open_cases:
            found.append(f"open_discipline_cases:{facts.open_cases}")
    elif target == "archive":
        found.extend(_archive_blockers(facts))
    return tuple(found)
