"""Playoff and cup completion integrity: pure audits over slot facts.

The bracket summary says who is alive; this module judges whether the
stored progression could have happened at all.  A decided slot whose
winner never played it, a team appearing twice in one round, a final
decided while a semi-final is still pending, a bye handed to a low
seed -- each is named as a finding with the round and slot, never
smoothed over.  Inputs are plain facts the adapter reads from stored
slots, so every rule is testable without a database and the same
audit runs over a live bracket or a proposed one.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _audit_bad

AUDIT_ROUNDS = ("round-of-64", "round-of-32", "round-of-16", "quarter-final",
                "semi-final", "final", "third-place")
AUDIT_STATUSES = ("empty", "seeded", "scheduled", "decided", "bye")


class SlotFact(NamedTuple):
    """One stored bracket slot, reduced to what integrity reads."""

    fact_round: str
    fact_slot: int
    fact_status: str
    fact_home_team: str | None = None
    fact_away_team: str | None = None
    fact_winner: str | None = None
    fact_home_seed: int | None = None
    fact_away_seed: int | None = None


class ProgressionAudit(NamedTuple):
    """Verdict over one bracket's progression, findings in slot order."""

    audit_findings: tuple[str, ...]
    audit_slots: int
    audit_decided: int
    audit_pending: int
    audit_byes: int
    audit_completion_bp: int
    audit_champion: str | None
    audit_sound: bool


def _audit_check_fact(fact: SlotFact) -> None:
    """Refuse a slot fact the audit cannot interpret at all."""
    _audit_bad(fact.fact_round not in AUDIT_ROUNDS, "audit_round",
               f"unknown bracket round {fact.fact_round!r}")
    _audit_bad(fact.fact_status not in AUDIT_STATUSES, "audit_status",
               f"unknown slot status {fact.fact_status!r}")
    _audit_bad(not 1 <= fact.fact_slot <= 64, "audit_slot",
               "slot number must lie in 1..64")
    for audit_seed in (fact.fact_home_seed, fact.fact_away_seed):
        _audit_bad(audit_seed is not None and not 1 <= audit_seed <= 64,
                   "audit_seed", "slot seeds must lie in 1..64")


def _audit_slot_findings(fact: SlotFact) -> list[str]:
    """Findings inside one slot: winner, sides and status agreeing."""
    audit_label = f"{fact.fact_round}:{fact.fact_slot}"
    audit_sides = [side for side in (fact.fact_home_team, fact.fact_away_team)
                   if side is not None]
    audit_found: list[str] = []
    if len(audit_sides) == 2 and audit_sides[0] == audit_sides[1]:
        audit_found.append(f"same_team_both_sides:{audit_label}:{audit_sides[0]}")
    if fact.fact_status == "decided":
        if fact.fact_winner is None:
            audit_found.append(f"decided_without_winner:{audit_label}")
        elif fact.fact_winner not in audit_sides:
            audit_found.append(f"winner_not_playing:{audit_label}:{fact.fact_winner}")
        if len(audit_sides) < 2:
            audit_found.append(f"decided_without_both_sides:{audit_label}")
    if fact.fact_status == "bye":
        if len(audit_sides) != 1:
            audit_found.append(f"bye_side_count:{audit_label}:{len(audit_sides)}")
        if fact.fact_winner is not None and audit_sides \
                and fact.fact_winner != audit_sides[0]:
            audit_found.append(f"bye_winner_mismatch:{audit_label}")
    if fact.fact_status in ("empty", "seeded", "scheduled") \
            and fact.fact_winner is not None:
        audit_found.append(f"winner_before_decision:{audit_label}")
    if fact.fact_status == "scheduled" and len(audit_sides) < 2:
        audit_found.append(f"scheduled_without_both_sides:{audit_label}")
    return audit_found
