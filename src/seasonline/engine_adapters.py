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

from seasonline import discipline_tariff, domain_standings
from seasonline.errors import InputError, RefusalError
from seasonline.fees_planning import instalment_plan
from seasonline.playoff_aggregate import Leg, aggregate_outcome, comeback_requirement
from seasonline.repository import Repository
from seasonline.standings_outlook import (
    magic_number,
    remaining_counts,
    strength_of_schedule,
    zone_certainty,
)
from seasonline.standings_projection import (
    ProjectionRow,
    ProjectionScoring,
    projection_table,
    rank_bounds,
    top_n_status,
)
from seasonline.timeutil import parse_date


def division_projection(repo: Repository, division_id: int, *, as_of: str,
                        top_n: int) -> dict[str, object]:
    """Points ranges, top-N certainty and magic numbers for a division.

    Remaining fixtures are the division's scheduled/confirmed/postponed
    rows; the table and scoring come from the live standings, so a
    voided result or a points deduction moves the projection exactly as
    it moves the table.  Certainty is conservative (see the engine):
    clinched means sealed under every completion, not merely likely.
    The ``summary`` roll-up counts clinched, eliminated, still-alive
    and position-locked teams and names the title-race state, so a
    reader need not recount the team rows to see whether the race is
    sealed, open, or mathematically down to the current leader.
    Zone certainty counts ride along only when promotion and
    relegation zones are both defined; otherwise they are ``None``,
    never a zero that would read as "nobody is safe" by accident.
    """
    table = domain_standings.standings(repo, division_id, as_of=as_of)
    if not table:
        raise RefusalError("projection_no_teams",
                           f"division {division_id} has no teams to project")
    division, season = domain_standings.division_season(repo, division_id)
    season_scoring = domain_standings.scoring_of(season)
    scoring = ProjectionScoring(win=season_scoring.win, draw=season_scoring.draw,
                                loss=season_scoring.loss)
    rows = [ProjectionRow(team_id=domain_standings.table_cell(row, "team_id"),
                          name=str(row["team"]),
                          points=domain_standings.table_cell(row, "points"),
                          played=domain_standings.table_cell(row, "played"),
                          difference=domain_standings.table_cell(row, "difference"),
                          scored=domain_standings.table_cell(row, "score_for"),
                          disciplinary=domain_standings.table_cell(row, "disciplinary"))
            for row in table]
    pairs = [(int(row["home_team_id"]), int(row["away_team_id"]))
             for row in repo.store.query("SELECT home_team_id, away_team_id FROM fixtures"
                 " WHERE division_id = ?"
                 " AND status IN ('scheduled', 'confirmed', 'postponed')"
                 " ORDER BY scheduled_on, kickoff_at, id", (division_id,))]
    counts = dict(remaining_counts(pairs, [row.team_id for row in rows]))
    ranges = {span.team_id: span
              for span in projection_table(rows, counts, scoring)}
    promotion = int(division["promotion_places"])
    relegation = int(division["relegation_places"])
    zones_defined = promotion >= 1 and relegation >= 1 \
        and promotion + relegation < len(rows)
    names = {row.team_id: row.name for row in rows}
    teams: list[dict[str, object]] = []
    for row in table:
        team_id = domain_standings.table_cell(row, "team_id")
        status = top_n_status(rows, counts, team_id, top_n, scoring)
        bounds = rank_bounds(rows, counts, team_id, scoring)
        magic = magic_number(rows, counts, team_id, top_n, scoring)
        strength = strength_of_schedule(rows, pairs, team_id)
        zone = zone_certainty(rows, counts, team_id,
                              promotion_places=promotion,
                              relegation_places=relegation,
                              scoring=scoring) if zones_defined else None
        span = ranges[team_id]
        teams.append({
            "position": row["position"], "team_id": team_id,
            "team": row["team"], "points": row["points"],
            "played": row["played"], "remaining": counts[team_id],
            "minimum_points": span.minimum, "maximum_points": span.maximum,
            "best_possible_position": bounds.best_position,
            "worst_possible_position": bounds.worst_position,
            "position_locked": bounds.position_locked,
            "clinched_top_n": status.clinched,
            "eliminated_top_n": status.eliminated,
            "threats": [names[threat] for threat in status.threats],
            "guaranteed_ahead": [names[ahead]
                                 for ahead in status.guaranteed_ahead],
            "magic_number": magic.points,
            "magic_achievable": magic.achievable,
            "champion_clinched": zone.champion_clinched if zone else None,
            "promotion_clinched": zone.promotion_clinched if zone else None,
            "promotion_eliminated": zone.promotion_eliminated if zone else None,
            "relegation_certain": zone.relegation_certain if zone else None,
            "relegation_avoided": zone.relegation_avoided if zone else None,
            "run_in_opponents": len(strength.opponents),
            "run_in_average_points": str(strength.average_opponent_points),
            "hardest_opponent": names.get(strength.hardest_opponent_id or -1),
            "easiest_opponent": names.get(strength.easiest_opponent_id or -1),
        })
    clinched = [team for team in teams if team["clinched_top_n"]]
    eliminated = [team for team in teams if team["eliminated_top_n"]]
    alive = [team for team in teams
             if not team["clinched_top_n"] and not team["eliminated_top_n"]]
    locked = [team for team in teams if team["position_locked"]]
    if clinched:
        title_race = "sealed"
    elif len(alive) == 1:
        title_race = "leader_only"
    elif not pairs:
        title_race = "complete"
    else:
        title_race = "open"
    summary = {
        "teams": len(teams),
        "clinched_top_n": len(clinched),
        "eliminated_top_n": len(eliminated),
        "alive_for_top_n": len(alive),
        "alive_teams": [team["team"] for team in alive],
        "positions_locked": len(locked),
        "locked_teams": [team["team"] for team in locked],
        "title_race": title_race,
        "magic_numbers_achievable": sum(
            1 for team in teams if team["magic_achievable"]),
        "zones_defined": zones_defined,
        "promotion_clinched": (
            sum(1 for team in teams if team["promotion_clinched"])
            if zones_defined else None),
        "promotion_eliminated": (
            sum(1 for team in teams if team["promotion_eliminated"])
            if zones_defined else None),
        "relegation_certain": (
            sum(1 for team in teams if team["relegation_certain"])
            if zones_defined else None),
        "relegation_avoided": (
            sum(1 for team in teams if team["relegation_avoided"])
            if zones_defined else None),
    }
    return {"division_id": division_id, "as_of": as_of, "top_n": top_n,
            "promotion_places": promotion, "relegation_places": relegation,
            "fixtures_remaining": len(pairs), "summary": summary,
            "teams": teams}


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
        "adjusted": {"matches": priced.matches,
                     "fine_cents": priced.fine_cents,
                     "points": priced.points,
                     "multiplier_bp": priced.multiplier_bp,
                     "prior_count": priced.prior_count},
        "known_offences": list(discipline_tariff.known_offences()),}


def _goal_pair(first: int | None, second: int | None,
               label: str) -> tuple[int, int] | None:
    """Both scores of a pair or neither; a half-recorded leg refuses."""
    if (first is None) != (second is None):
        raise InputError(f"{label}_pair",
                         f"{label} needs both team scores or neither")
    return None if first is None or second is None else (first, second)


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
    second = _goal_pair(second_leg_a_goals, second_leg_b_goals, "second_leg")
    if second is not None:
        legs.append(Leg(team_b, team_a, second[1], second[0]))
    outcome = aggregate_outcome(
        team_a, team_b, legs, away_goals_rule=away_goals,
        extra_time=_goal_pair(extra_time_a_goals, extra_time_b_goals,
                              "extra_time"),
        penalties=_goal_pair(penalties_a_goals, penalties_b_goals,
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
    """Preview an exact instalment split of an invoice's live balance.

    The plan is computed from the balance at preview time and writes
    nothing; payments still allocate through ``payment record``.  A
    closed invoice or a zero balance has nothing to split and refuses
    rather than producing a plan of zeroes.
    """
    invoice = repo.get("invoice", invoice_id)
    if invoice["status"] in ("void", "written-off"):
        raise RefusalError("invoice_not_open",
                           f"invoice {invoice_id} is {invoice['status']}")
    balance = int(invoice["balance_cents"] or 0)
    if balance <= 0:
        raise RefusalError("invoice_no_balance",
                           f"invoice {invoice_id} has no balance to split")
    plan = instalment_plan(balance, count,
                           parse_date(first_due, field="first_due"),
                           cadence=cadence, first_uplift_cents=first_uplift)
    return {"invoice_id": invoice_id, "status": invoice["status"],
            "balance_cents": balance, "count": count, "cadence": cadence,
            "total_cents": sum(item.amount_cents for item in plan),
            "instalments": [{"number": item.instalment_number,
                             "due_on": item.due_date.isoformat(),
                             "amount_cents": item.amount_cents}
                            for item in plan]}
