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
    if there < here:
        return "regress"
    return "advance" if there == here + 1 else "skip"


def phase_at_least(phase: str, floor: str) -> bool:
    """True when ``phase`` is ``floor`` or later in the lifecycle."""
    return phase_index(phase) >= phase_index(floor)


def phase_before(phase: str, ceiling: str) -> bool:
    """True when ``phase`` sits strictly before ``ceiling``."""
    return phase_index(phase) < phase_index(ceiling)
