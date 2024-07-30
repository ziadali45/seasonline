"""Live adapters binding the pure planning engines to stored rows.

The engines (``standings_projection``, ``discipline_tariff``,
``playoff_aggregate``, ``fees_planning``) reason over plain values and
refuse malformed input with typed codes.  This module is the one place
that reads repository rows into those values and renders verdicts back
as plain dicts, so a verb can never drift from the engine it exposes.
Nothing here writes: every adapter is a preview or a verdict, and the
mutating verbs keep owning state changes.
"""

from __future__ import annotations

from seasonline import discipline_tariff
from seasonline.errors import InputError, RefusalError
from seasonline.fees_planning import instalment_plan
from seasonline.money import stored_balance_cents
from seasonline.playoff_aggregate import (
    Leg,
    aggregate_outcome,
    comeback_requirement,
    score_pair,
)
from seasonline.projection_adapters import division_projection
from seasonline.repository import Repository
from seasonline.timeutil import parse_date

__all__ = ["division_projection"]


def case_tariff(repo: Repository, offence: str, *, prior_count: int = 0,
                aggravating_bp: int = 0,
                mitigating_bp: int = 0) -> dict[str, object]:
    """Published tariff for an offence, adjusted one way or the other.

    Repeat escalation and aggravating/mitigating adjustment are rival
    readings of the same record, so combining them refuses instead of
    inventing a composition the tariff never published.  This is a
    quote: ``case decide`` still records the sanction actually imposed.
    """
    del repo  # the tariff is published data, not stored state
    if prior_count and (aggravating_bp or mitigating_bp):
        raise InputError("tariff_adjustment_conflict",
                         "choose repeat escalation or factor adjustment")
    base = discipline_tariff.tariff_for(offence)
    priced = (discipline_tariff.repeat_escalation(offence, prior_count)
              if prior_count else discipline_tariff.price_offence(
                  offence, aggravating_bp, mitigating_bp))
    return { "offence": priced.offence,
        "adjustment": "repeat_escalation" if prior_count else "factors",
        "base": {"matches": base.matches, "fine_cents": base.fine_cents,
                 "points": base.points},
        "adjusted": discipline_tariff.priced_sanction_row(priced),
        "known_offences": list(discipline_tariff.known_offences()),}


def bracket_aggregate(repo: Repository, team_a: str, team_b: str, *,
                      first_leg_a_goals: int, first_leg_b_goals: int,
                      second_leg_a_goals: int | None = None,
                      second_leg_b_goals: int | None = None,
                      away_goals: bool = True,
                      extra_time_a_goals: int | None = None,
                      extra_time_b_goals: int | None = None,
                      penalties_a_goals: int | None = None,
                      penalties_b_goals: int | None = None,) -> dict[str, object]:
    """Decide a one- or two-leg tie; leg one is hosted by ``team_a``.

    Scores are named by team, not by venue, so the return leg (hosted
    by ``team_b``) cannot be transcribed backwards.  With one leg played
    the comeback table for the trailing side rides along; a decided tie
    supplied with extra time or penalties refuses in the engine.
    """
    del repo  # a tie verdict over named scores reads no stored rows
    legs = [Leg(team_a, team_b, first_leg_a_goals, first_leg_b_goals)]
    second = score_pair(second_leg_a_goals, second_leg_b_goals, "second_leg")
    if second is not None:
        legs.append(Leg(team_b, team_a, second[1], second[0]))
    outcome = aggregate_outcome(
        team_a, team_b, legs, away_goals_rule=away_goals,
        extra_time=score_pair(extra_time_a_goals, extra_time_b_goals,
                              "extra_time"),
        penalties=score_pair(penalties_a_goals, penalties_b_goals,
                             "penalties"))
    comeback: dict[str, object] | None = None
    if second is None:
        trailing, leading = ((team_b, team_a)
                             if first_leg_a_goals > first_leg_b_goals
                             else (team_a, team_b))
        need = comeback_requirement(trailing, leading, legs[0],
                                    second_leg_home=team_b,
                                    away_goals_rule=away_goals)
        comeback = {
            "team": need.team, "opponent": need.opponent,
            "aggregate_deficit": need.aggregate_deficit,
            "already_level_or_ahead": need.already_level_or_ahead,
            "scenarios": [{"opponent_goals": scenario[0],
                           "goals_for_extra_time": scenario[1],
                           "goals_to_win": scenario[2]}
                          for scenario in need.scenarios],}
    return {"team_a": team_a, "team_b": team_b, "legs_played": len(legs),
            "winner": outcome.winner, "team_a_goals": outcome.team_a_goals,
            "team_b_goals": outcome.team_b_goals,
            "away_goals_a": outcome.away_goals_a,
            "away_goals_b": outcome.away_goals_b,
            "decided_by": outcome.decided_by, "next_step": outcome.next_step,
            "comeback": comeback}


def invoice_instalment_plan(repo: Repository, invoice_id: int, *,
                            count: int, first_due: str,
                            cadence: str = "monthly",
                            first_uplift: int = 0) -> dict[str, object]:
    """Preview an exact instalment split of an plan_invoice's live balance.

    The plan is computed from the balance at preview time and writes
    nothing; payments still allocate through ``payment record``.  A
    closed plan_invoice or a zero balance has nothing to split and refuses
    rather than producing a plan of zeroes.
    """
    plan_invoice = repo.get("invoice", invoice_id)
    if plan_invoice["status"] in ("void", "written-off"):
        raise RefusalError("invoice_not_open",
                           f"invoice {invoice_id} is {plan_invoice['status']}")
    balance = stored_balance_cents(plan_invoice)
    if balance <= 0:
        raise RefusalError("invoice_no_balance",
                           f"invoice {invoice_id} has no balance to split")
    plan = instalment_plan(balance, count,
                           parse_date(first_due, field="first_due"),
                           cadence=cadence, first_uplift_cents=first_uplift)
    return {"invoice_id": invoice_id, "status": plan_invoice["status"],
            "balance_cents": balance, "count": count, "cadence": cadence,
            "total_cents": sum(item.amount_cents for item in plan),
            "instalments": [{"number": item.instalment_number,
                             "due_on": item.due_date.isoformat(),
                             "amount_cents": item.amount_cents}
                            for item in plan]}
