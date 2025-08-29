"""Academy release outcomes: retained, released, supported.

Release decisions are judged on the support declared around
them: every released player needs a declared next-step plan
before the decision reads as complete.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _release_bad

__all__ = ("ReleaseBoard", "ReleaseDecision", "release_board")

RELEASE_OUTCOMES = ("retained", "released", "scholarship_offered")


class ReleaseDecision(NamedTuple):
    """One academy player's declared end-of-stage decision."""

    release_player: str
    release_outcome: str
    release_next_step_declared: bool


class ReleaseBoard(NamedTuple):
    """Decision outcomes with unsupported releases named."""

    release_retained: int
    release_released: int
    release_scholarships: int
    release_unsupported: tuple[str, ...]
    release_verdict: str


def release_board(decisions: Sequence[ReleaseDecision]) -> ReleaseBoard:
    """Release outcomes and next-step support coverage."""
    refuse_empty(decisions, "release_no_decisions",
                 "no academy decisions declared")
    retained = released = scholarships = 0
    unsupported: list[str] = []
    for decision in decisions:
        _release_bad(decision.release_outcome not in RELEASE_OUTCOMES,
                     "release_outcome_unknown",
                     f"outcome {decision.release_outcome!r} unknown")
        if decision.release_outcome == "retained":
            retained += 1
        elif decision.release_outcome == "scholarship_offered":
            scholarships += 1
        else:
            released += 1
            if not decision.release_next_step_declared:
                unsupported.append(decision.release_player)
    verdict = ("unsupported_releases" if unsupported
               else "decisions_supported")
    return ReleaseBoard(retained, released, scholarships,
                        tuple(sorted(unsupported)), verdict)
