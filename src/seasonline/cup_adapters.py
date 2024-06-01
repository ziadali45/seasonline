"""Live cup boards: entry field, seeding pots and group draw.

Split from ``competition_adapters``: combined-calendar congestion
and the cup readiness calendar stay there, while the boards that
judge who may enter and how the draw seeds live here.  Entrants are
every team in the season with its live table position and approved
squad depth, batch-counted in one grouped query; nothing writes.
``competition_adapters`` re-exports these names for its callers.
"""

from __future__ import annotations

from seasonline.cup_draw import pot_group_draw, preliminary_draw
from seasonline.cup_entry import (
    CupEntrant,
    EntryField,
    bye_allocation,
    cup_entry_field,
    seeding_pots,
)
from seasonline.errors import RefusalError
from seasonline.money import basis_points_of
from seasonline.repository import Repository


def _season_entrants(repo: Repository, season_id: int, *,
                     as_of: str) -> list[CupEntrant]:
    """Every team in the season as a cup entrant, position included.

    Position is the live table position in the team's own division
    at ``as_of``; registered players are approved registrations for
    the season, counted in one grouped query for the whole season
    rather than a query per team.
    """
    from seasonline import domain_standings

    entry_season = repo.get("season", season_id)
    entry_divisions = repo.store.query(
        "SELECT id, tier FROM divisions WHERE season_id = ? ORDER BY tier, id",
        (int(entry_season["id"]),))
    if not entry_divisions:
        raise RefusalError("cup_entry_no_divisions",
                           f"season {season_id} has no divisions")
    squad_counts = {int(row["team_id"]): int(row["squad"]) for row in
                    repo.store.query(
                        "SELECT team_id, COUNT(*) AS squad FROM registrations"
                        " WHERE season_id = ? AND status = 'approved' GROUP BY team_id",
                        (season_id,))}
    team_status = {int(row["id"]): str(row["status"]) for row in repo.store.query(
        "SELECT t.id, t.status FROM teams t"
        " JOIN divisions d ON d.id = t.division_id WHERE d.season_id = ?",
        (int(entry_season["id"]),))}
    entrants: list[CupEntrant] = []
    for division in entry_divisions:
        table = domain_standings.standings(
            repo, int(division["id"]), as_of=as_of)
        for table_row in table:
            team_id = domain_standings.table_cell(table_row, "team_id")  # entrant id
            entrants.append(CupEntrant(
                entrant_team_id=team_id, entrant_name=str(table_row["team"]),
                entrant_tier=int(division["tier"]),
                entrant_position=domain_standings.table_cell(table_row, "position"),
                entrant_registered_players=squad_counts.get(team_id, 0),
                entrant_withdrawn=team_status.get(team_id) == "withdrawn"))
    return entrants


def _judged_entry_field(repo: Repository, season_id: int, *, as_of: str,
                        min_tier: int, max_tier: int,
                        min_registered_players: int) -> EntryField:
    """One home for judging a season's entrants against the gates."""
    return cup_entry_field(
        _season_entrants(repo, season_id, as_of=as_of), min_tier=min_tier,
        max_tier=max_tier, min_registered_players=min_registered_players)


def season_cup_entry(repo: Repository, season_id: int, *, as_of: str,
                     min_tier: int = 1, max_tier: int = 3,
                     min_registered_players: int = 11) -> dict[str, object]:
    """Cup entry field for a season: eligible seeds and named refusals."""
    field = _judged_entry_field(
        repo, season_id, as_of=as_of, min_tier=min_tier, max_tier=max_tier,
        min_registered_players=min_registered_players)
    return {"season_id": season_id, "as_of": as_of, "min_tier": min_tier,
            "max_tier": max_tier,
            "min_registered_players": min_registered_players,
            "eligible": field.field_eligible, "refused": field.field_refused,
            "eligible_basis_points": field.field_eligible_basis_points,
            "tiers_present": list(field.field_tiers_present),
            "teams": [{"team_id": line.entry_team_id, "team": line.entry_name,
                       "tier": line.entry_tier,
                       "eligible": line.entry_eligible,
                       "blockers": list(line.entry_blockers),
                       "seed_rank": line.entry_seed_rank}
                      for line in field.field_lines]}


PotsBoard = dict[str, object]


def season_cup_pots(repo: Repository, season_id: int, *, as_of: str,
                    pot_count: int = 4, min_tier: int = 1, max_tier: int = 3,
                    min_registered_players: int = 11) -> PotsBoard:
    """Seeding pots, byes and preliminary draw for the cup field.

    The entry field is judged first; pots and byes read only the
    eligible seeds, so a refused side can never appear in a pot by
    being named in the draw the operator prints.
    """
    pots_field = _judged_entry_field(repo, season_id, as_of=as_of,
                                     min_tier=min_tier, max_tier=max_tier,
                                     min_registered_players=min_registered_players,
                                     )
    pots = seeding_pots(pots_field, pot_count=pot_count)
    allocation = bye_allocation(pots_field)
    names = {line.entry_team_id: line.entry_name
             for line in pots_field.field_lines}
    return {"season_id": season_id, "as_of": as_of, "pot_count": pot_count,
            "eligible": pots_field.field_eligible,
            "refused": pots_field.field_refused,
            "pots": [{"pot": pot.pot_number, "teams": list(pot.pot_names),
                      "best_rank": pot.pot_best_rank,
                      "worst_rank": pot.pot_worst_rank} for pot in pots],
            "bracket_size": allocation.bye_bracket_size,
            "bye_teams": [names[team_id]
                          for team_id in allocation.bye_team_ids],
            "preliminary_ties": [{
                "tie": tie.tie_number, "home": tie.tie_home_name,
                "home_rank": tie.tie_home_rank, "away": tie.tie_away_name,
                "away_rank": tie.tie_away_rank, "rank_gap": tie.tie_rank_gap}
                for tie in preliminary_draw(pots_field)]}

# Movement boards live in movement_adapters; re-exported here so
# competition callers keep the one import home they already use.


GroupsBoard = dict[str, object]


def season_cup_groups(repo: Repository, season_id: int, *, as_of: str,
                      group_count: int = 4, min_tier: int = 1, max_tier: int = 3,
                      min_registered_players: int = 11) -> GroupsBoard:
    """One-per-pot group draw for the eligible cup field.

    Groups snake across pots so rank sums stay near-equal; the
    spread between strongest and weakest group is reported in
    basis points of the mean rank sum, so an operator can see how
    balanced the draw actually is before publishing it.
    """
    groups_field = _judged_entry_field(repo, season_id, as_of=as_of,
                                       min_tier=min_tier, max_tier=max_tier,
                                       min_registered_players=min_registered_players,
                                       )
    groups = pot_group_draw(groups_field, group_count=group_count)
    rank_sums = [group.group_rank_sum for group in groups]
    mean_sum = sum(rank_sums) // len(rank_sums)
    return {"season_id": int(season_id), "as_of": as_of,
            "group_count": group_count,
            "eligible": groups_field.field_eligible,
            "refused": groups_field.field_refused,
            "rank_sum_spread": max(rank_sums) - min(rank_sums),
            "spread_basis_points": basis_points_of(
                max(rank_sums) - min(rank_sums), mean_sum),
            "groups": [{"group": group.group_number,
                        "teams": list(group.group_names),
                        "rank_sum": group.group_rank_sum}
                       for group in groups]}
