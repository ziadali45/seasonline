"""Awards ceremony readiness and honours consistency boards.

Readiness composes stored award statuses, citations and
ceremony rows; the honours audit compares stored ceremonies
and trophy awards against the podium the brackets decided.
Nothing here invents a ballot, a citation or a champion.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass as _honours_fact_dc
from dataclasses import dataclass as _honours_line_dc
from dataclasses import dataclass as _readiness_fact_dc
from dataclasses import dataclass as _readiness_verdict_dc

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _board_bad
from seasonline.money import basis_points_of
from seasonline.playoff_honours import CEREMONY_PHASES


@_readiness_fact_dc(frozen=True, slots=True)
class ReadinessFact:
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


@_readiness_verdict_dc(frozen=True, slots=True)
class ReadinessVerdict:
    """Ceremony readiness with every blocker named."""

    ready_season_phase: str
    ready_awards_total: int = 0
    ready_decided_basis_points: int = 0
    ready_ceremony_bp: int = 0
    ready_citation_bp: int = 0
    ready_shortlist_bp: int = 0
    ready_blockers: tuple[str, ...] = ()
    ready_verdict: str = "blocked"


def readiness_verdict(fact: ReadinessFact) -> ReadinessVerdict:
    """Awards ceremony readiness from stored counts.

    Ready needs the awards phase, at least one awarded honour
    with citation and date, no shortlist still undecided, and a
    held ceremony for every complete bracket; nominations still
    open once the season is complete block separately, because
    the ceremony cannot honour a nominee nobody decided.  Each
    missing piece is a stable blocker code, never a silent pass,
    and ceremony, citation and shortlist shares are exact basis
    points beside the decided share.
    """
    _board_bad(not fact.ready_phase.strip(), "vote_readiness_phase", "season phase must be named")
    _board_bad(min(fact.ready_nominated, fact.ready_shortlisted, fact.ready_awarded,
                   fact.ready_withdrawn, fact.ready_citation_missing,
                   fact.ready_date_missing, fact.ready_ceremonies_scheduled,
                   fact.ready_ceremonies_held, fact.ready_brackets_complete,
                   fact.ready_brackets_total) < 0
               or fact.ready_brackets_complete > fact.ready_brackets_total
               or fact.ready_citation_missing > fact.ready_awarded
               or fact.ready_date_missing > fact.ready_awarded, "vote_readiness_counts",
               "readiness counts must be non-negative and within their totals")
    total = (fact.ready_nominated + fact.ready_shortlisted
             + fact.ready_awarded + fact.ready_withdrawn)
    readiness_blockers: list[str] = []
    if fact.ready_phase not in CEREMONY_PHASES:
        readiness_blockers.append(f"season_phase:{fact.ready_phase}")
    if not total:
        readiness_blockers.append("no_awards")
    if fact.ready_shortlisted:
        readiness_blockers.append(f"shortlist_undecided:{fact.ready_shortlisted}")
    if total and not fact.ready_awarded:
        readiness_blockers.append("no_awarded_honours")
    if fact.ready_citation_missing:
        readiness_blockers.append(f"citation_missing:{fact.ready_citation_missing}")
    if fact.ready_date_missing:
        readiness_blockers.append(f"awarded_on_missing:{fact.ready_date_missing}")
    if fact.ready_phase == "complete" and fact.ready_nominated:
        readiness_blockers.append(f"nominations_undecided:{fact.ready_nominated}")
    if fact.ready_ceremonies_held < fact.ready_brackets_complete:
        readiness_blockers.append(f"ceremonies_unheld:{fact.ready_brackets_complete}"
                        f"-{fact.ready_ceremonies_held}")
    return ReadinessVerdict(ready_season_phase=fact.ready_phase, ready_awards_total=total,
        ready_decided_basis_points=basis_points_of(fact.ready_awarded, total),
        ready_ceremony_bp=basis_points_of(fact.ready_ceremonies_held, fact.ready_brackets_complete),
        ready_citation_bp=basis_points_of(
            fact.ready_awarded - fact.ready_citation_missing, fact.ready_awarded),
        ready_shortlist_bp=basis_points_of(fact.ready_shortlisted, total),
        ready_blockers=tuple(readiness_blockers),
        ready_verdict="ready" if not readiness_blockers else "blocked")


@_honours_fact_dc(frozen=True, slots=True)
class HonoursFact:
    """One podium place: decided team against stored honours."""

    hon_bracket: str
    hon_place: int
    hon_trophy: str
    hon_expected_team: str | None
    hon_stored_team: str | None
    hon_award_status: str | None
    hon_ceremony_status: str | None


@_honours_line_dc(frozen=True, slots=True)
class HonoursLine(HonoursFact):
    """One podium place judged for honours consistency."""

    hon_flags: tuple[str, ...] = ()
    hon_verdict: str = "pending"


def honours_lines(facts: Sequence[HonoursFact]) -> tuple[HonoursLine, ...]:
    """Honours roll consistency per podium place, mismatches first.

    The expected team is the bracket's decided podium; the
    stored team is what the ceremony row names.  A held ceremony
    without an awarded trophy, a held ceremony for a podium the
    bracket never decided, or a stored team differing from the
    decided podium, is drift; a scheduled ceremony with the
    right podium is pending, not inconsistent.
    """
    refuse_empty(facts, "vote_honours_empty", "at least one honours fact is required")
    _board_bad(any(not placement.hon_bracket.strip() or not placement.hon_trophy.strip()
                   or placement.hon_place not in (1, 2, 3) for placement in facts),
               "vote_honours_place", "honours bracket, trophy and place 1..3 required")
    _board_bad(len({(placement.hon_bracket, placement.hon_place)
                    for placement in facts}) != len(facts),
               "vote_honours_duplicate", "honours places must be unique per bracket")
    placed: list[HonoursLine] = []
    for placement in facts:
        honours_flags: list[str] = []
        if placement.hon_expected_team and placement.hon_stored_team \
                and placement.hon_expected_team != placement.hon_stored_team:
            honours_flags.append("podium_mismatch")
        if placement.hon_expected_team and not placement.hon_stored_team:
            honours_flags.append("ceremony_missing")
        if placement.hon_ceremony_status == "held" and placement.hon_award_status != "awarded":
            honours_flags.append("trophy_not_awarded")
        if placement.hon_ceremony_status == "held" and not placement.hon_expected_team:
            honours_flags.append("ceremony_without_podium")
        if placement.hon_award_status == "awarded" and placement.hon_ceremony_status != "held":
            honours_flags.append("award_before_ceremony")
        verdict = ("inconsistent" if honours_flags else
                   "pending" if placement.hon_ceremony_status != "held" else "consistent")
        placed.append(HonoursLine(hon_bracket=placement.hon_bracket, hon_place=placement.hon_place,
            hon_trophy=placement.hon_trophy, hon_expected_team=placement.hon_expected_team,
            hon_stored_team=placement.hon_stored_team, hon_award_status=placement.hon_award_status,
            hon_ceremony_status=placement.hon_ceremony_status, hon_flags=tuple(honours_flags),
            hon_verdict=verdict))
    rank = {"inconsistent": 0, "pending": 1, "consistent": 2}
    return tuple(sorted(placed, key=lambda placement: (rank[placement.hon_verdict],
                                                placement.hon_bracket, placement.hon_place)))
