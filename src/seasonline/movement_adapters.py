"""Live adapters binding movement engines to stored rows.

Split from ``competition_adapters``: cup congestion/entry/pots stay
there, while the division movement board and the next-season
composition preview live here.  Tables are the live standings at an
explicit ``as_of``; places default to each division's declared
promotion/relegation places, and nothing here writes -- movement is
previewed and refused before any team row changes division.
``competition_adapters`` re-exports these names for its callers.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.movement_planning import (
    MovementPlan,
    MovementTeam,
    movement_plan,
    reprieve_plan,
)
from seasonline.movement_preview import (
    composition_preview,
    promotion_playoff_ties,
    tier_balance,
)
from seasonline.repository import Repository


def _division_movement_table(repo: Repository, division_id: int, *,
                             as_of: str) -> list[MovementTeam]:
    """Live division table as movement teams, withdrawal included."""
    from seasonline import domain_standings

    status_rows = {int(row["id"]): str(row["status"]) for row in repo.store.query(
        "SELECT id, status FROM teams WHERE division_id = ?",
        (int(division_id),))}
    return [MovementTeam(
        movement_team_id=domain_standings.table_cell(row, "team_id"),
        movement_name=str(row["team"]),
        movement_position=domain_standings.table_cell(row, "position"),
        movement_points=domain_standings.table_cell(row, "points"),
        movement_withdrawn=status_rows.get(
            domain_standings.table_cell(row, "team_id")) == "withdrawn")
        for row in domain_standings.standings(repo, division_id, as_of=as_of)]


MovementBoard = dict[str, object]


def division_movement(repo: Repository, division_id: int, *, as_of: str,
                      playoff_places: int = 0,
                      promotion_places: int | None = None,
                      relegation_places: int | None = None) -> MovementBoard:
    """Movement plan and reprieves for one division at ``as_of``.

    Places default to the division's declared promotion/relegation
    places; explicit overrides preview a different charter without
    editing the division.  ``complete`` is false while fixtures
    remain, so a mid-season board reads as a preview.
    """
    division = repo.get("division", division_id)
    promoted_places = (int(division["promotion_places"])
                       if promotion_places is None else promotion_places)
    relegated_places = (int(division["relegation_places"])
                        if relegation_places is None else relegation_places)
    movement_table = _division_movement_table(repo, division_id, as_of=as_of)
    if not movement_table:
        raise RefusalError("movement_no_teams",
                           f"division {division_id} has no teams")
    remaining = repo.store.scalar_int(
        "SELECT COUNT(*) FROM fixtures WHERE division_id = ?"
        " AND status IN ('scheduled','confirmed','postponed')",
        (int(division["id"]),))
    places = {"promotion_places": promoted_places,
              "relegation_places": relegated_places,
              "playoff_places": playoff_places}
    plan = movement_plan(movement_table, complete=remaining == 0, **places)
    reprieves = reprieve_plan(movement_table, **places)
    names = {team.movement_team_id: team.movement_name
             for team in movement_table}
    return {"division_id": division_id, "division": division["name"],
            "tier": int(division["tier"]), "as_of": as_of,
            "complete": plan.plan_complete,
            "fixtures_remaining": remaining,  # movement preview depth
            **places,
            "promoted": [names[team_id] for team_id in plan.plan_promoted_ids],
            "promotion_playoff": [names[team_id]
                                  for team_id in plan.plan_playoff_ids],
            "relegated": [names[team_id]
                          for team_id in plan.plan_relegated_ids],
            "staying": [names[team_id] for team_id in plan.plan_staying_ids],
            "withdrawn": [names[team_id]
                          for team_id in reprieves.reprieve_withdrawn_ids],
            "reprieved": [names[team_id]
                          for team_id in reprieves.reprieve_reprieved_ids],
            "unfilled_vacancies": reprieves.reprieve_unfilled_vacancies,
            "teams": [{"position": line.fate_position, "team": line.fate_name,
                       "fate": line.fate, "reason": line.fate_reason}
                      for line in reprieves.reprieve_lines]}


def season_composition(repo: Repository, season_id: int, *, as_of: str,
                       playoff_places: int = 0) -> dict[str, object]:
    """Next-season composition preview for every tier of a season.

    Each division's movement plan feeds its neighbours: promoted
    sides arrive in the tier above, relegated sides in the tier
    below, and the top tier's promoted sides leave the structure
    while the bottom tier's relegated sides drop out of it.  Tier
    balance judges each division against its current size as
    capacity, so a charter that unbalances a tier names itself.
    """
    composition_season = repo.get("season", season_id)
    composition_divisions = repo.store.query(
        "SELECT id, name, tier, promotion_places, relegation_places"
        " FROM divisions WHERE season_id = ? ORDER BY tier, id",
        (int(season_id),))
    if not composition_divisions:
        raise RefusalError("composition_no_divisions",
                           f"season {composition_season['id']} has no divisions to compose")
    plans: dict[int, MovementPlan] = {}
    names_by_division: dict[int, dict[int, str]] = {}
    for division in composition_divisions:
        division_table = _division_movement_table(
            repo, int(division["id"]), as_of=as_of)  # composition table
        plans[int(division["id"])] = movement_plan(
            division_table,
            promotion_places=int(division["promotion_places"]),
            relegation_places=int(division["relegation_places"]),
            playoff_places=playoff_places)  # composition charter
        names_by_division[int(division["id"])] = {
            team.movement_team_id: team.movement_name
            for team in division_table}
    tiers: list[dict[str, object]] = []
    for index, division in enumerate(composition_divisions):
        tier_division_id = int(division["id"])
        plan = plans[tier_division_id]
        arrivals: list[str] = []
        if index > 0:
            above = composition_divisions[index - 1]
            arrivals.extend(names_by_division[int(above["id"])][team_id]
                            for team_id in plans[int(above["id"])]
                            .plan_relegated_ids)
        if index + 1 < len(composition_divisions):
            below = composition_divisions[index + 1]
            arrivals.extend(names_by_division[int(below["id"])][team_id]
                            for team_id in plans[int(below["id"])]
                            .plan_promoted_ids)
        preview = composition_preview(plan, arriving_names=arrivals)
        balance = tier_balance(
            int(division["tier"]),
            current_size=len(names_by_division[tier_division_id]),
            arriving=len(arrivals),
            departing=len(preview.composition_departing_names),
            capacity=len(names_by_division[tier_division_id]))
        tiers.append({
            "division_id": tier_division_id, "division": division["name"],
            "tier": int(division["tier"]),
            "staying": list(preview.composition_staying_names),
            "arriving": list(preview.composition_arriving_names),
            "departing": list(preview.composition_departing_names),
            "next_season": list(preview.composition_next_names),
            "next_size": preview.composition_next_size,
            "balance_verdict": balance.balance_verdict,
            "headroom": balance.balance_headroom})
    return {"season_id": int(composition_season["id"]), "as_of": as_of,
            "playoff_places": playoff_places, "tiers": tiers,
            "balanced": all(tier["balance_verdict"] in
                            ("exact", "within_capacity") for tier in tiers)}


PlayoffBoard = dict[str, object]


def division_promotion_playoff(repo: Repository, division_id: int, *,
                               as_of: str, playoff_places: int = 4,
                               promotion_places: int | None = None) -> PlayoffBoard:
    """Promotion-playoff seeding for one division at ``as_of``."""
    playoff_division = repo.get("division", division_id)
    automatic = (int(playoff_division["promotion_places"])
                 if promotion_places is None else promotion_places)  # charter
    ties = promotion_playoff_ties(
        _division_movement_table(repo, division_id, as_of=as_of),
        promotion_places=automatic, playoff_places=playoff_places)
    return {"division_id": division_id,
            "division": playoff_division["name"], "as_of": as_of,
            "promotion_places": automatic, "playoff_places": playoff_places,
            "ties": [{"tie": tie.playoff_tie_number,
                      "first_leg_home": tie.playoff_home_name,
                      "first_leg_home_position": tie.playoff_home_position,
                      "away": tie.playoff_away_name,
                      "away_position": tie.playoff_away_position,
                      "second_leg_host": tie.playoff_away_name}
                     for tie in ties]}
