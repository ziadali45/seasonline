"""Playoff brackets: seeding, slot generation, winner advancement.

Seeding follows the standard fold (1 v 8, 4 v 5, 2 v 7, 3 v 6) so the top
seed's path stays hardest-last.  Bracket size must be a power of two; byes
are refused rather than invented -- choose a seed count the division can
fill, or seed fewer teams into a smaller bracket.
"""

from __future__ import annotations

from seasonline.domain_standings import standings
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from seasonline.store import Row

ROUND_NAMES = {2: "final", 4: "semi-final", 8: "quarter-final", 16: "round-of-16",
               32: "round-of-32", 64: "round-of-64"}


def _team_id(row: dict[str, object]) -> int:
    value = row["team_id"]
    if not isinstance(value, int):
        raise RefusalError("standings_row", "standings row has no team id")
    return value


def seed_order(size: int) -> list[int]:
    """Standard bracket seed order for ``size`` (power of two)."""
    if size < 2 or size & (size - 1):
        raise InputError("bracket_size", "bracket size must be a power of two >= 2")
    order = [1, 2]
    while len(order) < size:
        doubled = len(order) * 2
        order = [seed for pair in ((s, doubled + 1 - s) for s in order) for seed in pair]
    return order


def create_bracket(
    repo: Repository, *, division_id: int, name: str, seeds: int,
    actor: str, at: str, legs: int = 1,
) -> Row:
    seed_order(seeds)  # validates power of two
    if legs not in (1, 2):
        raise InputError("bracket_legs", "legs must be 1 or 2")
    with repo.store.transaction():
        bracket = repo.create(
            "playoff-bracket",
            {"division_id": division_id, "name": name, "seeds": seeds, "legs": legs},
            actor=actor, at=at, status="draft",
        )
        size = seeds
        while size >= 2:
            round_name = ROUND_NAMES[size]
            for slot in range(1, size // 2 + 1):
                repo.create(
                    "bracket-slot",
                    {"bracket_id": int(bracket["id"]), "round_name": round_name,
                     "slot_number": slot},
                    actor=actor, at=at, status="empty",
                )
            size //= 2
        repo.set_derived("playoff-bracket", int(bracket["id"]),
                         {"slots_total": seeds - 1, "slots_filled": 0}, at=at)
        return repo.get("playoff-bracket", int(bracket["id"]))


def seed_bracket(
    repo: Repository, bracket_id: int, *, as_of: str, actor: str, at: str
) -> list[Row]:
    """Fill first-round slots from the live standings top ``seeds``."""
    with repo.store.transaction():
        bracket = repo.get("playoff-bracket", bracket_id)
        if bracket["status"] != "draft":
            raise RefusalError("bracket_not_draft", f"bracket is {bracket['status']}")
        table = standings(repo, int(bracket["division_id"]), as_of=as_of)
        seeds = int(bracket["seeds"])
        if len(table) < seeds:
            raise RefusalError(
                "bracket_teams",
                f"division has {len(table)} teams, bracket needs {seeds}",
            )
        order = seed_order(seeds)
        first_round = ROUND_NAMES[seeds]
        slots = repo.store.query(
            "SELECT * FROM bracket_slots WHERE bracket_id = ? AND round_name = ?"
            " ORDER BY slot_number",
            (bracket_id, first_round),
        )
        filled: list[Row] = []
        for slot, home_seed, away_seed in zip(
            slots, order[0::2], order[1::2], strict=True
        ):
            home_team = _team_id(table[home_seed - 1])
            away_team = _team_id(table[away_seed - 1])
            repo.update(
                "bracket-slot", int(slot["id"]),
                {"home_seed": home_seed, "away_seed": away_seed,
                 "home_team_id": home_team, "away_team_id": away_team},
                actor=actor, at=at,
            )
            filled.append(repo.transition("bracket-slot", int(slot["id"]), "seeded",
                                          actor=actor, at=at, domain=True))
        repo.set_derived("playoff-bracket", bracket_id,
                         {"slots_filled": len(filled)}, at=at)
        repo.transition("playoff-bracket", bracket_id, "seeded",
                        actor=actor, at=at, domain=True)
        return filled


def record_slot_winner(
    repo: Repository, slot_id: int, *, winner_team_id: int, actor: str, at: str
) -> dict[str, object]:
    """Decide a slot and advance the winner into the next round slot."""
    with repo.store.transaction():
        slot = repo.get("bracket-slot", slot_id)
        if slot["status"] not in ("seeded", "scheduled"):
            raise RefusalError("slot_not_decidable", f"slot is {slot['status']}")
        if winner_team_id not in (slot["home_team_id"], slot["away_team_id"]):
            raise RefusalError("slot_winner", "winner is not playing this slot")
        repo.update("bracket-slot", slot_id, {"winner_team_id": winner_team_id},
                    actor=actor, at=at)
        decided = repo.transition("bracket-slot", slot_id, "decided",
                                  actor=actor, at=at, domain=True)
        bracket_id = int(slot["bracket_id"])
        rounds = list(ROUND_NAMES.values())
        # Order rounds largest-first as stored; find the next smaller round.
        sizes = sorted(ROUND_NAMES, reverse=True)
        current_size = next(s for s in sizes if ROUND_NAMES[s] == slot["round_name"])
        advanced: Row | None = None
        champion: int | None = None
        if current_size == 2:
            champion = winner_team_id
            repo.transition("playoff-bracket", bracket_id, "complete",
                            actor=actor, at=at, domain=True)
        else:
            next_round = ROUND_NAMES[current_size // 2]
            next_slot_number = (int(slot["slot_number"]) + 1) // 2
            next_slot = repo.store.query_one(
                "SELECT * FROM bracket_slots WHERE bracket_id = ? AND round_name = ?"
                " AND slot_number = ?",
                (bracket_id, next_round, next_slot_number),
            )
            if next_slot is None:
                raise RefusalError("slot_next_missing", "next round slot does not exist")
            side = "home_team_id" if int(slot["slot_number"]) % 2 == 1 else "away_team_id"
            repo.update("bracket-slot", int(next_slot["id"]), {side: winner_team_id},
                        actor=actor, at=at)
            fresh = repo.get("bracket-slot", int(next_slot["id"]))
            if fresh["home_team_id"] and fresh["away_team_id"] \
                    and fresh["status"] == "empty":
                fresh = repo.transition("bracket-slot", int(next_slot["id"]), "seeded",
                                        actor=actor, at=at, domain=True)
            advanced = fresh
            bracket = repo.get("playoff-bracket", bracket_id)
            if bracket["status"] == "seeded":
                repo.transition("playoff-bracket", bracket_id, "active",
                                actor=actor, at=at, domain=True)
        _ = rounds
        return {"slot": decided, "advanced_to": advanced, "champion_team_id": champion}


def bracket_view(repo: Repository, bracket_id: int) -> list[Row]:
    repo.get("playoff-bracket", bracket_id)
    return repo.store.query(
        "SELECT s.round_name, s.slot_number, s.status,"
        " h.name AS home_team, a.name AS away_team, w.name AS winner"
        " FROM bracket_slots s"
        " LEFT JOIN teams h ON h.id = s.home_team_id"
        " LEFT JOIN teams a ON a.id = s.away_team_id"
        " LEFT JOIN teams w ON w.id = s.winner_team_id"
        " WHERE s.bracket_id = ?"
        " ORDER BY CASE s.round_name"
        "   WHEN 'round-of-64' THEN 6 WHEN 'round-of-32' THEN 5"
        "   WHEN 'round-of-16' THEN 4 WHEN 'quarter-final' THEN 3"
        "   WHEN 'semi-final' THEN 2 WHEN 'final' THEN 1 ELSE 0 END DESC,"
        " s.slot_number",
        (bracket_id,),
    )
