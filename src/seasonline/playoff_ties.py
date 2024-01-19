"""Recording a bracket tie result through the aggregate ladder.

Scores are named by slot side (home team / away team), never by venue,
so the return leg -- hosted by the away team -- cannot be transcribed
backwards.  The bracket's own ``legs`` and ``away_goals_rule`` settings
govern the tie; an undecided ladder (level aggregate awaiting extra
time, or extra time awaiting penalties) refuses with the next step
named and writes nothing, rather than advancing a coin toss.
"""

from __future__ import annotations

from seasonline.domain_playoffs import advance_winner, decidable_slot
from seasonline.errors import RefusalError
from seasonline.playoff_aggregate import Leg, aggregate_outcome, score_pair
from seasonline.repository import Repository, atomic


@atomic("record_bracket_tie")
def record_tie(
    repo: Repository, slot_id: int, *, first_home_goals: int,
    first_away_goals: int, actor: str, at: str,
    second_home_goals: int | None = None,
    second_away_goals: int | None = None,
    extra_time_home_goals: int | None = None,
    extra_time_away_goals: int | None = None,
    penalties_home_goals: int | None = None,
    penalties_away_goals: int | None = None) -> dict[str, object]:
    """Decide one slot from its leg scores and advance the winner."""
    slot = decidable_slot(repo, slot_id)
    bracket = repo.get("playoff-bracket", int(slot["bracket_id"]))
    second_leg = score_pair(second_home_goals, second_away_goals, "second_leg")
    if int(bracket["legs"]) == 2 and second_leg is None:
        raise RefusalError("tie_second_leg_required",
                           "a two-legged tie needs the return leg score")
    if int(bracket["legs"]) == 1 and second_leg is not None:
        raise RefusalError("tie_single_leg",
                           "a one-legged tie takes no return leg score")
    home_id, away_id = int(slot["home_team_id"]), int(slot["away_team_id"])
    legs = [Leg(str(home_id), str(away_id),
                first_home_goals, first_away_goals)]
    if second_leg is not None:
        legs.append(Leg(str(away_id), str(home_id),
                        second_leg[1], second_leg[0]))
    outcome = aggregate_outcome(
        str(home_id), str(away_id), legs,
        away_goals_rule=bool(bracket["away_goals_rule"]),
        extra_time=score_pair(extra_time_home_goals,
                               extra_time_away_goals, "extra_time"),
        penalties=score_pair(penalties_home_goals,
                              penalties_away_goals, "penalties"))
    if outcome.winner is None:
        raise RefusalError("tie_undecided",
                           f"tie is level; next step is {outcome.next_step}")
    winner_id = int(outcome.winner)
    repo.update("bracket-slot", slot_id, {"winner_team_id": winner_id},
                actor=actor, at=at)  # winner recorded before advancement
    decided_slot = repo.domain_transition(
        "bracket-slot", slot_id, "decided", actor, at)
    advanced_to, champion_id = advance_winner(
        repo, decided_slot, winner_id, actor=actor, at=at)
    return {"slot": decided_slot, "winner_team_id": winner_id,
            "decided_by": outcome.decided_by,
            "aggregate_home_goals": outcome.team_a_goals,
            "aggregate_away_goals": outcome.team_b_goals,
            "away_goals_home": outcome.away_goals_a,
            "away_goals_away": outcome.away_goals_b,
            "legs_played": len(legs), "advanced_to": advanced_to,
            "champion_team_id": champion_id}
