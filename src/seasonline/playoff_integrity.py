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
    _audit_bad(not 1 <= fact.fact_slot <= 64, "audit_slot", "slot number must lie in 1..64")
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
                audit_findings.append( f"team_twice_in_round:{audit_round}:{audit_team}")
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
                audit_findings.append( f"decided_before_feeder:{audit_round}_before_{audit_feeder}")
    audit_finals = [fact for fact in facts if fact.fact_round == "final"]
    if len(audit_finals) > 1:
        audit_findings.append(f"multiple_finals:{len(audit_finals)}")
    audit_decided_count = sum(1 for fact in facts
                              if fact.fact_status in ("decided", "bye"))
    audit_champion = next((fact.fact_winner for fact in audit_finals
                           if fact.fact_status == "decided"), None)
    return ProgressionAudit( audit_findings=tuple(audit_findings), audit_slots=len(facts),
        audit_decided=audit_decided_count, audit_pending=len(facts) - audit_decided_count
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
    _audit_bad(not 1 <= record.tie_slot <= 64, "tie_slot", "tie slot must lie in 1..64")
    _audit_bad(not 1 <= len(record.tie_legs) <= 2, "tie_legs",
               "a tie record carries one or two legs")
    tie_legs = tuple( Leg(home_team=record.tie_team_a if tie_index == 0 else record.tie_team_b,
            away_team=record.tie_team_b if tie_index == 0 else record.tie_team_a,
            home_goals=tie_leg[0], away_goals=tie_leg[1])
        for tie_index, tie_leg in enumerate(record.tie_legs))
    tie_outcome = aggregate_outcome( record.tie_team_a, record.tie_team_b, tie_legs,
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
        tie_findings.append( f"recorded_winner_contradicts_ladder:{tie_label}:"
            f"{record.tie_recorded_winner}!={tie_outcome.winner}")
    return TieVerification( verify_round=record.tie_round, verify_slot=record.tie_slot,
        verify_ladder_winner=tie_outcome.winner, verify_recorded_winner=record.tie_recorded_winner,
        verify_decided_by=tie_outcome.decided_by,
        verify_aggregate=(tie_outcome.team_a_goals, tie_outcome.team_b_goals),
        verify_away_goals=(tie_outcome.away_goals_a, tie_outcome.away_goals_b),
        verify_findings=tuple(tie_findings))


class AggregateBoard(NamedTuple):
    """Verification roll-up over every recorded tie of a bracket."""

    board_ties: int
    board_verified: int
    board_contradicted: int
    board_undecided: int
    board_unrecorded: int
    board_findings: tuple[str, ...]
    board_decided_by: tuple[tuple[str, int], ...]
    board_sound: bool


def aggregate_board(records: Sequence[TieRecord], *,
                    away_goals_rule: bool) -> AggregateBoard:
    """Verify a bracket's recorded ties as one board.

    Each tie is judged by ``verify_tie_record``; the board counts
    verified, contradicted, undecided-with-winner and
    decided-without-winner ties separately because each needs a
    different operator action, and tallies how the ladder decided
    the sound ties (aggregate, away goals, extra time, penalties).
    An empty board is sound with zero ties -- a bracket with no
    decided slot has nothing to contradict yet.
    """
    board_verdicts = [verify_tie_record(board_record, away_goals_rule=away_goals_rule)
                      for board_record in records]
    board_findings = tuple(board_finding for board_verdict in board_verdicts
                           for board_finding in board_verdict.verify_findings)
    board_by_step: dict[str, int] = {}
    for board_verdict in board_verdicts:
        if not board_verdict.verify_findings \
                and board_verdict.verify_ladder_winner is not None:
            board_by_step[board_verdict.verify_decided_by] = \
                board_by_step.get(board_verdict.verify_decided_by, 0) + 1
    return AggregateBoard( board_ties=len(board_verdicts),
        board_verified=sum(1 for board_v in board_verdicts
                           if not board_v.verify_findings
                           and board_v.verify_ladder_winner is not None),
        board_contradicted=sum(1 for board_f in board_findings
                               if board_f.startswith("recorded_winner_")),
        board_undecided=sum(1 for board_f in board_findings
                            if board_f.startswith("winner_recorded_")),
        board_unrecorded=sum(1 for board_f in board_findings
                             if board_f.startswith("decided_tie_")), board_findings=board_findings,
        board_decided_by=tuple(sorted(board_by_step.items())), board_sound=not board_findings)


class ChampionStep(NamedTuple):
    """One round of the champion's route: opponent, seeds, outcome."""

    step_round: str
    step_slot: int
    step_opponent: str | None
    step_champion_seed: int | None
    step_opponent_seed: int | None
    step_seed_gap: int | None
    step_outcome: str


class ChampionPath(NamedTuple):
    """The champion's full route with upset and bye tallies."""

    path_champion: str
    path_steps: tuple[ChampionStep, ...]
    path_wins: int
    path_byes: int
    path_upsets: int
    path_hardest_opponent: str | None
    path_findings: tuple[str, ...]


def champion_path(facts: Sequence[SlotFact], champion: str) -> ChampionPath:
    """Trace one team's route through a bracket it is said to have won.

    Steps are the slots the champion played, opening round first,
    third-place excluded (the champion never plays it).  A step is
    a bye, a win, or -- a finding -- a loss or an undecided slot on
    the supposed champion's route.  An upset is a win over a better
    (lower-numbered) seed; the hardest opponent is the best seed
    beaten.  A champion who never appears, or who did not win the
    final, is named in findings rather than traced as fact.
    """
    _audit_bad(not champion.strip(), "path_champion", "champion must be named")
    for path_fact in facts:
        _audit_check_fact(path_fact)
    path_name = champion.strip()
    path_played = [fact for fact in facts if fact.fact_round != "third-place"
                   and path_name in (fact.fact_home_team, fact.fact_away_team)]
    path_played.sort(key=lambda fact: (AUDIT_ROUNDS.index(fact.fact_round), fact.fact_slot))
    path_steps: list[ChampionStep] = []
    path_findings: list[str] = []
    if not path_played:
        path_findings.append(f"champion_not_in_bracket:{path_name}")
    for path_fact in path_played:
        path_is_home = path_fact.fact_home_team == path_name
        path_opponent = (path_fact.fact_away_team if path_is_home
                         else path_fact.fact_home_team)
        path_own_seed = (path_fact.fact_home_seed if path_is_home
                         else path_fact.fact_away_seed)
        path_opp_seed = (path_fact.fact_away_seed if path_is_home
                         else path_fact.fact_home_seed)
        if path_fact.fact_status == "bye":
            path_outcome = "bye"
        elif path_fact.fact_status == "decided" \
                and path_fact.fact_winner == path_name:
            path_outcome = "win"
        elif path_fact.fact_status == "decided":
            path_outcome = "loss"
            path_findings.append( f"champion_lost:{path_fact.fact_round}:{path_fact.fact_slot}")
        else:
            path_outcome = "pending"
            path_findings.append(
                f"champion_route_pending:{path_fact.fact_round}:{path_fact.fact_slot}")
        path_steps.append(ChampionStep(
            step_round=path_fact.fact_round, step_slot=path_fact.fact_slot,
            step_opponent=path_opponent, step_champion_seed=path_own_seed,
            step_opponent_seed=path_opp_seed, step_seed_gap=(path_opp_seed - path_own_seed
                           if path_own_seed is not None
                           and path_opp_seed is not None else None), step_outcome=path_outcome))
    path_final = next((fact for fact in facts if fact.fact_round == "final"), None)
    if path_final is None:
        path_findings.append("no_final_slot")
    elif path_final.fact_winner != path_name:
        path_findings.append(f"final_winner_is_not_champion:{path_name}")
    path_beaten = [step for step in path_steps if step.step_outcome == "win"
                   and step.step_opponent_seed is not None]
    path_hardest = min(path_beaten, key=lambda step: step.step_opponent_seed or 99, default=None)
    return ChampionPath( path_champion=path_name, path_steps=tuple(path_steps),
        path_wins=sum(1 for step in path_steps if step.step_outcome == "win"),
        path_byes=sum(1 for step in path_steps if step.step_outcome == "bye"),
        path_upsets=sum(1 for step in path_steps if step.step_outcome == "win"
                        and step.step_seed_gap is not None
                        and step.step_seed_gap < 0),
        path_hardest_opponent=(path_hardest.step_opponent
                               if path_hardest is not None else None),
        path_findings=tuple(path_findings))


class BracketStanding(NamedTuple):
    """One bracket's completion standing inside a season of cups."""

    standing_name: str
    standing_status: str
    standing_slots: int
    standing_decided: int
    standing_completion_bp: int
    standing_champion: str | None
    standing_findings: tuple[str, ...]


class CupCompletion(NamedTuple):
    """Season-wide cup completion: every bracket, blockers named."""

    cup_brackets: tuple[BracketStanding, ...]
    cup_complete: int
    cup_in_progress: int
    cup_not_started: int
    cup_blockers: tuple[str, ...]
    cup_all_complete: bool


def cup_completion(brackets: Sequence[tuple[str, str, Sequence[SlotFact]]],
                   ) -> CupCompletion:
    """Judge completion integrity across a season's cup brackets.

    A bracket counts complete only when its stored status says so,
    every slot is decided or a bye, a champion exists, and the
    progression audit is sound -- a ``complete`` status over pending
    slots is a blocker, not a completion.  Draft brackets with no
    decided slot are not started; anything between is in progress.
    Duplicate bracket names refuse, because blockers name brackets.
    """
    cup_names = [cup_name for cup_name, _status, _facts in brackets]
    _audit_bad(len(set(cup_names)) != len(cup_names), "cup_duplicate_name",
               "cup brackets are named once each")
    cup_standings: list[BracketStanding] = []
    cup_blockers: list[str] = []
    for cup_name, cup_status, cup_facts in brackets:
        _audit_bad(not cup_name.strip(), "cup_name", "cup bracket must be named")
        if cup_facts:
            cup_audit = audit_progression(cup_facts)
            cup_decided, cup_slots = cup_audit.audit_decided, cup_audit.audit_slots
            cup_bp, cup_champion = cup_audit.audit_completion_bp, cup_audit.audit_champion
            cup_findings = cup_audit.audit_findings
        else:
            cup_decided = cup_slots = cup_bp = 0
            cup_champion, cup_findings = None, ()
        cup_standings.append(BracketStanding( standing_name=cup_name, standing_status=cup_status,
            standing_slots=cup_slots, standing_decided=cup_decided,
            standing_completion_bp=cup_bp, standing_champion=cup_champion,
            standing_findings=cup_findings))
        if cup_status == "complete" and cup_decided < cup_slots:
            cup_blockers.append(
                f"complete_with_pending_slots:{cup_name}:{cup_slots - cup_decided}")
        if cup_status == "complete" and cup_champion is None:
            cup_blockers.append(f"complete_without_champion:{cup_name}")
        if cup_findings:
            cup_blockers.append(f"progression_findings:{cup_name}:{len(cup_findings)}")
        if cup_status not in ("complete", "archived") and cup_slots \
                and cup_decided == cup_slots and cup_champion is not None:
            cup_blockers.append(f"decided_but_not_complete:{cup_name}:{cup_status}")
    cup_complete_count = sum(1 for standing in cup_standings
                             if standing.standing_status == "complete"
                             and standing.standing_decided == standing.standing_slots
                             and standing.standing_champion is not None
                             and not standing.standing_findings)
    cup_not_started_count = sum(1 for standing in cup_standings
                                if not standing.standing_decided
                                and (not standing.standing_slots
                                     or standing.standing_status == "draft"))
    return CupCompletion( cup_brackets=tuple(cup_standings), cup_complete=cup_complete_count,
        cup_in_progress=len(cup_standings) - cup_complete_count - cup_not_started_count,
        cup_not_started=cup_not_started_count, cup_blockers=tuple(cup_blockers),
        cup_all_complete=bool(cup_standings)
        and cup_complete_count == len(cup_standings) and not cup_blockers)


class SeedingAudit(NamedTuple):
    """Seeding integrity: fold pairings, byes and seed coverage."""

    seeding_entrants: int
    seeding_bracket_size: int
    seeding_byes: int
    seeding_findings: tuple[str, ...]
    seeding_sound: bool


def audit_seeding(facts: Sequence[SlotFact], *, entrants: int) -> SeedingAudit:
    """Audit opening-round seeding against the fold plan.

    The opening round is the largest round present.  Its slots
    must carry exactly the fold pairings for ``entrants``: seed
    ``s`` meets ``size + 1 - s``, byes land on the highest seeds,
    and every seed 1..entrants appears once.  A swapped pairing
    or a bye handed to a low seed is named slot by slot, because
    seeding fairness is decided before a ball is kicked.
    """
    from seasonline.playoff_bracket import field_plan, first_round_pairings

    seeding_plan = field_plan(entrants)
    seeding_opening = seeding_plan.rounds[0]
    seeding_slots = sorted((fact for fact in facts
                            if fact.fact_round == seeding_opening),
                           key=lambda fact: fact.fact_slot)
    seeding_findings: list[str] = []
    seeding_expected = first_round_pairings(entrants)
    if len(seeding_slots) != len(seeding_expected):
        seeding_findings.append(
            f"opening_slot_count:{len(seeding_slots)}/{len(seeding_expected)}")
    seeding_seen: list[int] = []
    for seeding_fact, seeding_pairing in zip(seeding_slots, seeding_expected, strict=False):
        seeding_label = f"{seeding_opening}:{seeding_fact.fact_slot}"
        if seeding_fact.fact_home_seed != seeding_pairing.home_seed:
            seeding_findings.append(
                f"home_seed_mismatch:{seeding_label}:"
                f"{seeding_fact.fact_home_seed}!={seeding_pairing.home_seed}")
        if seeding_fact.fact_away_seed != seeding_pairing.away_seed:
            seeding_findings.append(
                f"away_seed_mismatch:{seeding_label}:"
                f"{seeding_fact.fact_away_seed}!={seeding_pairing.away_seed}")
        seeding_seen.extend(seed for seed in (seeding_fact.fact_home_seed,
                                              seeding_fact.fact_away_seed)
                            if seed is not None)
        if seeding_pairing.away_seed is None \
                and seeding_fact.fact_status not in ("bye", "decided"):
            seeding_findings.append(f"bye_not_recorded:{seeding_label}")
    seeding_missing = sorted(set(range(1, entrants + 1)) - set(seeding_seen))
    if seeding_missing:
        seeding_findings.append(
            "seeds_missing:" + ",".join(str(seed) for seed in seeding_missing))
    seeding_duplicated = sorted(seed for seed in set(seeding_seen)
                                if seeding_seen.count(seed) > 1)
    if seeding_duplicated:
        seeding_findings.append(
            "seeds_duplicated:"
            + ",".join(str(seed) for seed in seeding_duplicated))
    return SeedingAudit(
        seeding_entrants=entrants, seeding_bracket_size=seeding_plan.bracket_size,
        seeding_byes=seeding_plan.byes,
        seeding_findings=tuple(seeding_findings),
        seeding_sound=not seeding_findings)


def audit_advancement(facts: Sequence[SlotFact]) -> tuple[str, ...]:
    """Verify decided winners were placed into the next round.

    Slot ``n`` of a round feeds slot ``(n + 1) // 2`` of the next,
    home side for odd ``n`` and away for even -- the same mapping
    advancement writes.  A decided winner missing from that side,
    or a different team sitting there, is named.  Bye recipients
    advance identically.  Third-place and final winners advance
    nowhere and are not judged here.
    """
    advance_by_key = {(fact.fact_round, fact.fact_slot): fact for fact in facts}
    advance_findings: list[str] = []
    for advance_fact in facts:
        if advance_fact.fact_status not in ("decided", "bye"):
            continue
        advance_winner = advance_fact.fact_winner or advance_fact.fact_home_team
        if advance_winner is None or advance_fact.fact_round in (
                "final", "third-place"):
            continue
        advance_index = AUDIT_ROUNDS.index(advance_fact.fact_round)
        advance_next_round = AUDIT_ROUNDS[advance_index + 1]
        if advance_next_round == "third-place":
            continue
        advance_target = advance_by_key.get(
            (advance_next_round, (advance_fact.fact_slot + 1) // 2))
        advance_label = f"{advance_fact.fact_round}:{advance_fact.fact_slot}"
        if advance_target is None:
            advance_findings.append(f"next_slot_missing:{advance_label}")
            continue
        advance_placed = (advance_target.fact_home_team
                          if advance_fact.fact_slot % 2 == 1
                          else advance_target.fact_away_team)
        if advance_placed != advance_winner:
            advance_findings.append(
                f"winner_not_advanced:{advance_label}:{advance_winner}"
                f"->{advance_next_round}:{advance_target.fact_slot}")
    return tuple(advance_findings)
