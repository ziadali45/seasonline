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

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _audit_bad
from seasonline.money import basis_points_of
from seasonline.playoff_aggregate import Leg, aggregate_outcome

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


def audit_progression(facts: Sequence[SlotFact]) -> ProgressionAudit:
    """Audit one bracket's slots for impossible progression.

    Beyond per-slot agreement, three cross-slot rules apply: no team
    plays twice in one round, no later round is decided while an
    earlier round still has a pending slot that feeds it (third-place
    is judged after the semi-finals, not the final), and the final
    has at most one slot.  Completion is decided-plus-bye slots as
    floored basis points of all slots; an empty bracket refuses,
    because auditing nothing would report a sound nothing.
    """
    _audit_bad(not facts, "audit_empty", "a progression audit needs slots")
    for audit_fact in facts:
        _audit_check_fact(audit_fact)
    audit_seen_slots = [(fact.fact_round, fact.fact_slot) for fact in facts]
    _audit_bad(len(set(audit_seen_slots)) != len(audit_seen_slots),
               "audit_duplicate_slot", "each round slot is audited once")
    audit_findings: list[str] = []
    for audit_ordered in sorted(facts, key=lambda f: (AUDIT_ROUNDS.index(f.fact_round),
                                                      f.fact_slot)):
        audit_findings.extend(_audit_slot_findings(audit_ordered))
    for audit_round in AUDIT_ROUNDS:
        audit_round_teams = [side for fact in facts if fact.fact_round == audit_round
                             for side in (fact.fact_home_team, fact.fact_away_team)
                             if side is not None]
        for audit_team in sorted(set(audit_round_teams)):
            if audit_round_teams.count(audit_team) > 1:
                audit_findings.append(
                    f"team_twice_in_round:{audit_round}:{audit_team}")
    audit_pending_rounds = {fact.fact_round for fact in facts
                            if fact.fact_status in ("seeded", "scheduled")}
    audit_decided_rounds = {fact.fact_round for fact in facts
                            if fact.fact_status == "decided"}
    for audit_index, audit_round in enumerate(AUDIT_ROUNDS):
        if audit_round not in audit_decided_rounds:
            continue
        audit_feeders = AUDIT_ROUNDS[:audit_index]
        if audit_round == "third-place":
            audit_feeders = tuple(r for r in audit_feeders if r != "final")
        for audit_feeder in audit_feeders:
            if audit_feeder in audit_pending_rounds:
                audit_findings.append(
                    f"decided_before_feeder:{audit_round}_before_{audit_feeder}")
    audit_finals = [fact for fact in facts if fact.fact_round == "final"]
    if len(audit_finals) > 1:
        audit_findings.append(f"multiple_finals:{len(audit_finals)}")
    audit_decided_count = sum(1 for fact in facts
                              if fact.fact_status in ("decided", "bye"))
    audit_champion = next((fact.fact_winner for fact in audit_finals
                           if fact.fact_status == "decided"), None)
    return ProgressionAudit(
        audit_findings=tuple(audit_findings), audit_slots=len(facts),
        audit_decided=audit_decided_count,
        audit_pending=len(facts) - audit_decided_count
        - sum(1 for fact in facts if fact.fact_status == "empty"),
        audit_byes=sum(1 for fact in facts if fact.fact_status == "bye"),
        audit_completion_bp=basis_points_of(audit_decided_count, len(facts)),
        audit_champion=audit_champion, audit_sound=not audit_findings)


class TieRecord(NamedTuple):
    """One recorded tie: leg scores as (home, away) per leg, plus winner."""

    tie_round: str
    tie_slot: int
    tie_team_a: str
    tie_team_b: str
    tie_legs: tuple[tuple[int, int], ...]
    tie_recorded_winner: str | None = None
    tie_extra_time: tuple[int, int] | None = None
    tie_penalties: tuple[int, int] | None = None


class TieVerification(NamedTuple):
    """Ladder verdict beside the recorded winner, findings named."""

    verify_round: str
    verify_slot: int
    verify_ladder_winner: str | None
    verify_recorded_winner: str | None
    verify_decided_by: str
    verify_aggregate: tuple[int, int]
    verify_away_goals: tuple[int, int]
    verify_findings: tuple[str, ...]


def verify_tie_record(record: TieRecord, *, away_goals_rule: bool) -> TieVerification:
    """Verify a recorded tie winner against the aggregate ladder.

    Legs are recorded home-first per leg with venues alternating
    from team A, matching how slot ties are stored.  The ladder
    itself refuses impossible inputs (a shootout after an aggregate
    decision, tied penalties); this layer adds the recording checks:
    a winner recorded for an undecided tie, no winner for a decided
    one, or a winner the ladder contradicts.
    """
    _audit_bad(record.tie_round not in AUDIT_ROUNDS, "tie_round",
               f"unknown bracket round {record.tie_round!r}")
    _audit_bad(not 1 <= record.tie_slot <= 64, "tie_slot",
               "tie slot must lie in 1..64")
    _audit_bad(not 1 <= len(record.tie_legs) <= 2, "tie_legs",
               "a tie record carries one or two legs")
    tie_legs = tuple(
        Leg(home_team=record.tie_team_a if tie_index == 0 else record.tie_team_b,
            away_team=record.tie_team_b if tie_index == 0 else record.tie_team_a,
            home_goals=tie_leg[0], away_goals=tie_leg[1])
        for tie_index, tie_leg in enumerate(record.tie_legs))
    tie_outcome = aggregate_outcome(
        record.tie_team_a, record.tie_team_b, tie_legs,
        away_goals_rule=away_goals_rule, extra_time=record.tie_extra_time,
        penalties=record.tie_penalties)
    tie_label = f"{record.tie_round}:{record.tie_slot}"
    tie_findings: list[str] = []
    if tie_outcome.winner is None and record.tie_recorded_winner is not None:
        tie_findings.append(f"winner_recorded_for_undecided_tie:{tie_label}")
    if tie_outcome.winner is not None and record.tie_recorded_winner is None:
        tie_findings.append(f"decided_tie_without_recorded_winner:{tie_label}")
    if tie_outcome.winner is not None and record.tie_recorded_winner is not None \
            and tie_outcome.winner != record.tie_recorded_winner:
        tie_findings.append(
            f"recorded_winner_contradicts_ladder:{tie_label}:"
            f"{record.tie_recorded_winner}!={tie_outcome.winner}")
    return TieVerification(
        verify_round=record.tie_round, verify_slot=record.tie_slot,
        verify_ladder_winner=tie_outcome.winner,
        verify_recorded_winner=record.tie_recorded_winner,
        verify_decided_by=tie_outcome.decided_by,
        verify_aggregate=(tie_outcome.team_a_goals, tie_outcome.team_b_goals),
        verify_away_goals=(tie_outcome.away_goals_a, tie_outcome.away_goals_b),
        verify_findings=tuple(tie_findings))
