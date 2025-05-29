"""Awards ceremony readiness and honours consistency boards.

Readiness composes stored award statuses, citations and
ceremony rows; the honours audit compares stored ceremonies
and trophy awards against the podium the brackets decided.
Nothing here invents a ballot, a citation or a champion.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _board_bad
from seasonline.money import basis_points_of

CEREMONY_PHASES = ("playoffs", "awards", "complete")


class ReadinessFact(NamedTuple):
    """Stored awards and ceremony counts for one season."""

    ready_phase: str
    ready_nominated: int = 0
    ready_shortlisted: int = 0
    ready_awarded: int = 0
    ready_withdrawn: int = 0
    ready_citation_missing: int = 0
    ready_date_missing: int = 0
    ready_ceremonies_scheduled: int = 0
    ready_ceremonies_held: int = 0
    ready_brackets_complete: int = 0
    ready_brackets_total: int = 0


class ReadinessVerdict(NamedTuple):
    """Ceremony readiness with every blocker named."""

    ready_phase: str
    ready_awards_total: int
    ready_decided_basis_points: int
    ready_blockers: tuple[str, ...]
    ready_verdict: str


def readiness_verdict(fact: ReadinessFact) -> ReadinessVerdict:
    """Awards ceremony readiness from stored counts.

    Ready needs the awards phase, at least one awarded honour
    with citation and date, no shortlist still undecided, and a
    held ceremony for every complete bracket.  Each missing
    piece is a stable blocker code, never a silent pass.
    """
    _board_bad(not fact.ready_phase.strip(), "vote_readiness_phase",
               "season phase must be named")
    _board_bad(min(fact.ready_nominated, fact.ready_shortlisted, fact.ready_awarded,
                   fact.ready_withdrawn, fact.ready_citation_missing,
                   fact.ready_date_missing, fact.ready_ceremonies_scheduled,
                   fact.ready_ceremonies_held, fact.ready_brackets_complete,
                   fact.ready_brackets_total) < 0
               or fact.ready_brackets_complete > fact.ready_brackets_total
               or fact.ready_citation_missing > fact.ready_awarded
               or fact.ready_date_missing > fact.ready_awarded,
               "vote_readiness_counts",
               "readiness counts must be non-negative and within their totals")
    total = (fact.ready_nominated + fact.ready_shortlisted
             + fact.ready_awarded + fact.ready_withdrawn)
    blockers: list[str] = []
    if fact.ready_phase not in CEREMONY_PHASES:
        blockers.append(f"season_phase:{fact.ready_phase}")
    if not total:
        blockers.append("no_awards")
    if fact.ready_shortlisted:
        blockers.append(f"shortlist_undecided:{fact.ready_shortlisted}")
    if total and not fact.ready_awarded:
        blockers.append("no_awarded_honours")
    if fact.ready_citation_missing:
        blockers.append(f"citation_missing:{fact.ready_citation_missing}")
    if fact.ready_date_missing:
        blockers.append(f"awarded_on_missing:{fact.ready_date_missing}")
    if fact.ready_ceremonies_held < fact.ready_brackets_complete:
        blockers.append(f"ceremonies_unheld:{fact.ready_brackets_complete}"
                        f"-{fact.ready_ceremonies_held}")
    return ReadinessVerdict(ready_phase=fact.ready_phase, ready_awards_total=total,
        ready_decided_basis_points=basis_points_of(fact.ready_awarded, total),
        ready_blockers=tuple(blockers),
        ready_verdict="ready" if not blockers else "blocked")
