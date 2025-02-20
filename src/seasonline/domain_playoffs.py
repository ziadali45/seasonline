"""Playoff brackets: seeding, slot generation, winner advancement.

Seeding follows the standard fold (1 v 8, 4 v 5, 2 v 7, 3 v 6) so the
top seed's path stays hardest-last.  Fields need not be a power of
two: the bracket sizes up and the highest seeds receive byes, recorded
as decided-by-bye slots whose winner is advanced immediately, so the
next round is populated exactly as if the match had been played.
Field arithmetic lives in ``playoff_bracket``; this module stores it.
"""

from __future__ import annotations

from seasonline import season_lifecycle as life
from seasonline.domain_season import require_phase
from seasonline.domain_standings import standings
from seasonline.errors import InputError, RefusalError, require_status
from seasonline.playoff_bracket import (
    ROUND_NAMES,
    field_plan,
    first_round_pairings,
    seed_order,
    size_for_round,
)
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import BRACKET_SLOT_TEAMS
from seasonline.store import Row

__all__ = ["ROUND_NAMES",
    "advance_winner", "bracket_and_division",
    "bracket_view", "create_bracket",
    "decidable_slot", "record_slot_winner",
    "seed_bracket", "seed_order",
]


def _team_id(row: dict[str, object]) -> int:
    team_value = row["team_id"]
    if not isinstance(team_value, int):
        raise RefusalError("standings_row", "standings row has no team id")
    return team_value


def _slots_of(repo: Repository, bracket_id: int, round_name: str) -> list[Row]:
    return repo.store.query("SELECT * FROM bracket_slots WHERE bracket_id = ? AND round_name = ?"
        " ORDER BY slot_number", (bracket_id, round_name))


def advance_winner(repo: Repository, slot: Row, winner_team_id: int, *,
             actor: str, at: str) -> tuple[Row | None, int | None]:
    """Place a decided slot's winner into the next round (or crown it).

    Returns ``(next_slot, champion_team_id)``; exactly one is set,
    except that a final crowns and a non-final advances.  The next
    slot becomes ``seeded`` only once both sides are known, so a bye
    recipient can wait there while its opponent is still playing.
    """
    bracket_id = int(slot["bracket_id"])
    if slot["round_name"] == "third-place":
        return None, None  # consolation winner advances nowhere
    if slot["round_name"] == "semi-final":
        _place_third_place_loser(repo, slot, winner_team_id, actor=actor, at=at)
    current_size = size_for_round(str(slot["round_name"]))
    if current_size == 2:
        repo.domain_transition("playoff-bracket", bracket_id, "complete", actor, at)
        return None, winner_team_id
    next_slot_number = (int(slot["slot_number"]) + 1) // 2
    target = repo.store.query_one(
        "SELECT * FROM bracket_slots WHERE bracket_id = ? AND round_name = ?"
        " AND slot_number = ?", (bracket_id, ROUND_NAMES[current_size // 2], next_slot_number))
    if target is None:
        raise RefusalError("slot_next_missing", "next round slot does not exist")
    side = "home_team_id" if int(slot["slot_number"]) % 2 == 1 else "away_team_id"
    seed_side = "home_seed" if side == "home_team_id" else "away_seed"
    winner_seed = slot["home_seed"] if winner_team_id == slot["home_team_id"] \
        else slot["away_seed"]
    repo.update("bracket-slot", int(target["id"]), {side: winner_team_id, seed_side: winner_seed},
                actor=actor, at=at)  # seed travels with the advancing team
    advance_advanced_slot = repo.get("bracket-slot", int(target["id"]))
    if advance_advanced_slot["home_team_id"] and advance_advanced_slot["away_team_id"] \
            and advance_advanced_slot["status"] == "empty":
        advance_advanced_slot = repo.domain_transition("bracket-slot", int(target["id"]),
                                       "seeded", actor, at)
    advance_bracket = repo.get("playoff-bracket", bracket_id)
    if advance_bracket["status"] == "seeded":
        repo.domain_transition("playoff-bracket", bracket_id, "active", actor, at)
    return advance_advanced_slot, None


def _place_third_place_loser(repo: Repository, slot: Row, winner_team_id: int, *, actor: str,
                             at: str) -> None:
    """Drop a semi-final loser into the third-place slot, if one exists.

    Semi slot 1's loser is the home side, slot 2's the away side; the
    slot seeds itself once both losers are known.  Brackets declared
    without a third-place slot simply have nowhere to place losers.
    """
    place_consolation = _slots_of(repo, int(slot["bracket_id"]), "third-place")
    if not place_consolation:
        return
    place_loser_id = (int(slot["away_team_id"])
                if winner_team_id == slot["home_team_id"]
                else int(slot["home_team_id"]))
    loser_seed = (slot["away_seed"] if winner_team_id == slot["home_team_id"]
                  else slot["home_seed"])
    side = "home" if int(slot["slot_number"]) == 1 else "away"
    place_target = place_consolation[0]
    repo.update("bracket-slot", int(place_target["id"]),
                {f"{side}_team_id": place_loser_id, f"{side}_seed": loser_seed}, actor=actor, at=at)
    place_placed_slot = repo.get("bracket-slot", int(place_target["id"]))
    if place_placed_slot["home_team_id"] and place_placed_slot["away_team_id"] \
            and place_placed_slot["status"] == "empty":
        repo.domain_transition("bracket-slot", int(place_target["id"]), "seeded", actor, at)


@atomic("create_bracket")
def create_bracket(repo: Repository, *, division_id: int, name: str, seeds: int,
    actor: str, at: str, legs: int = 1, away_goals: bool = False, third_place: bool = False) -> Row:
    """Declare a bracket for ``seeds`` entrants (byes sized by the plan).

    ``third_place`` adds a consolation slot fed by the semi-final
    losers; it needs a semi-final round, so fields under four refuse.
    """
    plan = field_plan(seeds)
    if legs not in (1, 2):
        raise InputError("bracket_legs", "legs must be 1 or 2")
    if third_place and seeds < 4:
        raise InputError("bracket_third_place",
                         "a third-place playoff needs at least four entrants")
    create_bracket = repo.create("playoff-bracket",
        {"division_id": division_id, "name": name, "seeds": seeds,
         "legs": legs, "away_goals_rule": away_goals}, actor=actor, at=at, status="draft")
    for create_round_size in (plan.bracket_size >> create_shift for create_shift in
                       range(plan.bracket_size.bit_length() - 1)):
        for slot_number in range(1, create_round_size // 2 + 1):
            repo.create("bracket-slot", {"bracket_id": int(create_bracket["id"]),
                         "round_name": ROUND_NAMES[create_round_size], "slot_number": slot_number},
                        actor=actor, at=at, status="empty")
    if third_place:
        repo.create("bracket-slot", {"bracket_id": int(create_bracket["id"]),
                     "round_name": "third-place", "slot_number": 1},
                    actor=actor, at=at, status="empty")
    repo.set_derived("playoff-bracket", int(create_bracket["id"]),
                     {"slots_total": plan.total_slots + int(third_place), "slots_filled": 0}, at=at)
    return repo.get("playoff-bracket", int(create_bracket["id"]))


@atomic("seed_bracket")
def seed_bracket(
    repo: Repository, bracket_id: int, *, as_of: str, actor: str, at: str) -> list[Row]:
    """Fill first-round slots from the live standings top ``seeds``.

    Bye slots are decided on the spot and their winners advanced, so
    the returned rows include them with status ``bye``.
    """
    seed_seeded_bracket, seed_division = bracket_and_division(repo, bracket_id)
    require_status(seed_seeded_bracket, ("draft",), "bracket_not_draft", "bracket")
    require_phase(repo, int(seed_division["season_id"]), life.PLAYING_PHASES)
    seed_table = standings(repo, int(seed_seeded_bracket["division_id"]), as_of=as_of)
    seed_entrants = int(seed_seeded_bracket["seeds"])
    if len(seed_table) < seed_entrants:
        raise RefusalError("bracket_teams",
            f"division has {len(seed_table)} teams, bracket needs {seed_entrants}")
    seed_plan = field_plan(seed_entrants)
    slots = _slots_of(repo, bracket_id, seed_plan.rounds[0])
    filled: list[Row] = []
    for slot, seed_pairing in zip(slots, first_round_pairings(seed_entrants), strict=True):
        seed_home_team = _team_id(seed_table[seed_pairing.home_seed - 1])
        seed_away_team = (_team_id(seed_table[seed_pairing.away_seed - 1])
                     if seed_pairing.away_seed is not None else None)
        repo.update("bracket-slot", int(slot["id"]), {"home_seed": seed_pairing.home_seed,
                     "away_seed": seed_pairing.away_seed,
                     "home_team_id": seed_home_team, "away_team_id": seed_away_team,
                     "winner_team_id": seed_home_team if seed_pairing.away_seed is None else None},
                    actor=actor, at=at)
        status = "bye" if seed_pairing.away_seed is None else "seeded"
        filled.append(repo.domain_transition("bracket-slot", int(slot["id"]), status, actor, at))
    repo.set_derived("playoff-bracket", bracket_id, {"slots_filled": len(filled)}, at=at)
    repo.domain_transition("playoff-bracket", bracket_id, "seeded", actor, at)
    for slot_row in filled:
        if slot_row["status"] == "bye":
            advance_winner(repo, slot_row, int(slot_row["winner_team_id"]), actor=actor, at=at)
    return [repo.get("bracket-slot", int(seed_row["id"])) for seed_row in filled]


def bracket_and_division(repo: Repository, bracket_id: int) -> tuple[Row, Row]:
    """Bracket row plus its division, the pair bracket views need."""
    bracket_bracket = repo.get("playoff-bracket", bracket_id)
    return bracket_bracket, repo.get("division", int(bracket_bracket["division_id"]))


def decidable_slot(repo: Repository, slot_id: int) -> Row:
    """Slot row ready to decide, or a typed refusal naming its status."""
    slot = repo.get("bracket-slot", slot_id)
    require_status(slot, ("seeded", "scheduled"), "slot_not_decidable", "slot")
    return slot


@atomic("record_slot_winner")
def record_slot_winner(repo: Repository, slot_id: int, *, winner_team_id: int, actor: str,
    at: str) -> dict[str, object]:
    """Decide a slot and advance the winner into the next round slot."""
    record_slot = decidable_slot(repo, slot_id)
    if winner_team_id not in (record_slot["home_team_id"], record_slot["away_team_id"]):
        raise RefusalError("slot_winner", "winner is not playing this slot")
    repo.update("bracket-slot", slot_id, {"winner_team_id": winner_team_id}, actor=actor, at=at)
    decided = repo.domain_transition("bracket-slot", slot_id, "decided", actor, at)
    record_advanced, champion = advance_winner(repo, decided, winner_team_id, actor=actor, at=at)
    return {"slot": decided, "advanced_to": record_advanced, "champion_team_id": champion,
            "third_place_team_id": (winner_team_id
                                    if decided["round_name"] == "third-place"
                                    else None)}


def bracket_view(repo: Repository, bracket_id: int) -> list[Row]:
    """Every slot with team names and seeds, opening round first."""
    repo.get("playoff-bracket", bracket_id)
    return repo.store.query("SELECT s.id AS slot_id, s.round_name, s.slot_number, s.status,"
        " s.home_seed, s.away_seed, s.fixture_id," + BRACKET_SLOT_TEAMS + " WHERE s.bracket_id = ?"
        " ORDER BY CASE s.round_name"
        "   WHEN 'round-of-64' THEN 6 WHEN 'round-of-32' THEN 5"
        "   WHEN 'round-of-16' THEN 4 WHEN 'quarter-final' THEN 3"
        "   WHEN 'semi-final' THEN 2 WHEN 'final' THEN 1 ELSE 0 END DESC,"
        " s.slot_number", (bracket_id,))
