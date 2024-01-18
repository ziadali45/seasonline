"""Bracket paths: seeding fairness, progression, placement, qualification.

The only arbitrary ordering anywhere is alphabetical team name as the
final documented group-ranking tie-break, so identical inputs always
give identical output.  Refusal helpers are imported from
``playoff_aggregate`` rather than copied.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _refuse
from seasonline.playoff_aggregate import _named

_STAGE_DEPTH = {"round_of_16": 0, "quarter": 1, "semi": 2, "final": 3}
_PLACEMENT = {"semi": ("3rd place", 2), "quarter": ("5th-8th", 4),
              "round_of_16": ("9th-16th", 8)}


class FairnessAudit(NamedTuple):
    """Seed-sum balance across a round (seed s should meet seed 2n+1-s)."""

    pairing_sums: tuple[int, ...]
    expected_sum: int
    max_deviation: int
    total_deviation: int
    balanced: bool
    widest_seed_gap: int

class Slot(NamedTuple):
    """One bracket slot; a winner with one side empty records a bye."""

    slot_id: str
    stage: str
    slot_team_a: str | None
    slot_team_b: str | None
    slot_winner: str | None

class Progression(NamedTuple):
    """Alive/eliminated sets, final reachability and the champion path."""

    alive: tuple[str, ...]
    eliminated: tuple[str, ...]
    final_reachable: tuple[str, ...]
    finalists: tuple[str, ...]
    champion: str | None
    champion_path: tuple[str, ...]
    pending_slots: tuple[str, ...]

class GroupEntry(NamedTuple):
    """A finished group row; disciplinary points are lower-is-better."""

    entry_team: str
    points: int
    goal_difference: int
    goals_for: int
    disciplinary_points: int

class Qualifier(NamedTuple):
    """A team advancing from its group, with the route it took."""

    qualifier_team: str
    qualifier_group: str
    group_rank: int
    route: str
    qualifier_points: int
    qualifier_goal_difference: int

def _roster(names: list[str], seeds: list[int], prefix: str) -> None:
    """Shared unique-name/unique-positive-seed guard for draw-like inputs."""
    _refuse(len(set(names)) != len(names) or any(not n.strip() for n in names),
            f"{prefix}_teams", "team names must be unique and non-blank")
    _refuse(len(set(seeds)) != len(seeds) or any(s < 1 for s in seeds),
            f"{prefix}_seeds", "seeds must be unique positive integers")

def seeding_fairness_audit(pairings: Sequence[tuple[str, int, str, int]]) -> FairnessAudit:
    """Audit seed sums against the fair-draw expectation of 2n+1 per pairing.

    Seeds must be exactly 1..2n, each team once; a malformed draw is
    refused rather than scored against a guessed expectation.
    """
    _refuse(not pairings, "audit_empty", "at least one pairing is required")
    teams = [name for pairing in pairings for name in (pairing[0], pairing[2])]
    seeds = [seed for pairing in pairings for seed in (pairing[1], pairing[3])]
    _roster(teams, list(range(1, len(teams) + 1)), "audit")
    _refuse(sorted(seeds) != list(range(1, 2 * len(pairings) + 1)), "audit_seed_set",
            f"seeds must be exactly 1..{2 * len(pairings)}")
    sums = tuple(first + second for _, first, _, second in pairings)
    expected = 2 * len(pairings) + 1
    deviations = tuple(abs(total - expected) for total in sums)
    gaps = tuple(abs(first - second) for _, first, _, second in pairings)
    return FairnessAudit(sums, expected, max(deviations), sum(deviations),
                         all(total == expected for total in sums), max(gaps))

def next_round_pairings(survivors: Sequence[tuple[str, int]], *,
                        mode: str) -> tuple[tuple[str, str], ...]:
    """Pair survivors reseeded (best plays worst) or on fixed bracket paths.

    ``fixed`` pairs neighbours in the supplied order, so an upset winner
    inherits the favourite's path; ``reseed`` re-sorts by seed so the best
    survivor always draws the worst.
    """
    _refuse(mode not in ("reseed", "fixed"), "pairing_mode",
            f"mode must be reseed or fixed, got {mode!r}")
    _refuse(len(survivors) < 2 or len(survivors) % 2 == 1, "pairing_count",
            "survivors must be an even number, at least two")
    _roster([n for n, _ in survivors], [s for _, s in survivors], "pairing")
    if mode == "fixed":
        names = [name for name, _ in survivors]
        return tuple((names[i], names[i + 1]) for i in range(0, len(names), 2))
    ordered = [name for name, _ in sorted(survivors, key=lambda entry: entry[1])]
    return tuple((ordered[i], ordered[-1 - i]) for i in range(len(ordered) // 2))

def bracket_progression(slots: Sequence[Slot]) -> Progression:
    """Derive alive/eliminated/final-reachable sets from slot results.

    Only losing a decided slot eliminates a team; winners awaiting a
    populated next slot stay alive.  After the final, only the champion
    is final-reachable.  Reachability orders by deepest stage, then name.
    """
    _refuse(not slots, "bracket_empty", "at least one bracket slot is required")
    identifiers = [slot.slot_id for slot in slots]
    _refuse(len(set(identifiers)) != len(identifiers)
            or any(not item.strip() for item in identifiers),
            "bracket_slot_ids", "slot ids must be unique and non-blank")
    finals = [slot for slot in slots if slot.stage == "final"]
    _refuse(len(finals) > 1, "bracket_finals", "a bracket has at most one final slot")
    deepest: dict[str, int] = {}
    beaten: set[str] = set()
    for slot in slots:
        _refuse(slot.stage not in _STAGE_DEPTH, "bracket_stage",
                f"unknown stage {slot.stage!r} in {slot.slot_id}")
        present = [n for n in (slot.slot_team_a, slot.slot_team_b) if n is not None]
        _refuse(len(set(present)) != len(present), "bracket_same_team",
                f"slot {slot.slot_id} lists a team twice")
        _refuse(slot.slot_winner is not None and slot.slot_winner not in present,
                "bracket_winner", f"winner of {slot.slot_id} did not play in it")
        for name in present:
            deepest[name] = max(deepest.get(name, -1), _STAGE_DEPTH[slot.stage])
        if slot.slot_winner is not None:
            beaten.update(n for n in present if n != slot.slot_winner)
    champion = finals[0].slot_winner if finals else None
    alive_names = sorted(name for name in deepest if name not in beaten)
    reachable = [champion] if champion is not None else sorted(
        alive_names, key=lambda name: (-deepest[name], name))
    finalists = tuple(n for n in (finals[0].slot_team_a, finals[0].slot_team_b)
                      if n is not None) if finals else ()
    by_stage = sorted(slots, key=lambda s: (_STAGE_DEPTH[s.stage], s.slot_id))
    path = tuple(s.slot_id for s in by_stage if champion is not None and s.slot_winner == champion)
    pending = tuple(s.slot_id for s in by_stage if s.slot_winner is None)
    return Progression(tuple(alive_names), tuple(sorted(beaten)), tuple(reachable),
                       finalists, champion, path, pending)

def placement_pairings(
        entries: Sequence[tuple[str, int, str]]) -> tuple[tuple[str, str, str, int, int], ...]:
    """Order consolation brackets from the round each team went out in.

    Semi-final losers contest 3rd place; quarter-final losers a 5th-8th
    bracket, round-of-16 losers 9th-16th, each paired best seed against
    worst.  A partial cohort for a stage is refused: bands need everyone.
    Rows are ``(label, team_a, team_b, seed_a, seed_b)``.
    """
    _refuse(not entries, "placement_empty", "at least one eliminated team is required")
    _roster([n for n, _, _ in entries], [s for _, s, _ in entries], "placement")
    unknown = [entry for entry in entries if entry[2] not in _PLACEMENT]
    _refuse(bool(unknown), "placement_stage",
            f"no placement band for stage {unknown[0][2]!r}" if unknown else "bad stage")
    pairings: list[tuple[str, str, str, int, int]] = []
    for stage, (label, size) in _PLACEMENT.items():
        cohort = sorted((e for e in entries if e[2] == stage), key=lambda e: e[1])
        _refuse(bool(cohort) and len(cohort) != size, "placement_cohort",
                f"{stage} losers must number {size}, got {len(cohort)}")
        for index in range(len(cohort) // 2):
            top, bottom = cohort[index], cohort[-1 - index]
            pairings.append((label, top[0], bottom[0], top[1], bottom[1]))
    return tuple(pairings)

def _rank_key(entry: GroupEntry) -> tuple[int, int, int, int, str]:
    return (-entry.points, -entry.goal_difference, -entry.goals_for,
            entry.disciplinary_points, entry.entry_team)

def group_qualification(groups: Mapping[str, Sequence[GroupEntry]], *,
                        top_per_group: int, best_runners_up: int) -> tuple[Qualifier, ...]:
    """Advance the top ``top_per_group`` per group plus best next-placed teams.

    One ranking ladder everywhere: points, goal difference, goals for,
    fewer disciplinary points, then team name.  Only the side immediately
    below the cut can claim a runner-up place.  Output is group by group
    (alphabetical, then rank), runners-up last in cross-group order.
    """
    _refuse(not groups, "groups_empty", "at least one group is required")
    _refuse(top_per_group < 1, "groups_top", "top_per_group must be at least one")
    _refuse(not 0 <= best_runners_up <= len(groups), "groups_runners",
            "best_runners_up cannot exceed the group count")
    seen: set[str] = set()
    ranked: dict[str, list[GroupEntry]] = {}
    for group_name in sorted(groups):
        rows = list(groups[group_name])
        needed = top_per_group + (1 if best_runners_up else 0)
        _refuse(len(rows) < needed, "group_too_small",
                f"group {group_name} needs at least {needed} teams")
        for entry_row in rows:
            _named(entry_row.entry_team, f"group {group_name} team")
            _refuse(entry_row.entry_team in seen, "group_team_twice",
                    f"{entry_row.entry_team} appears in two groups")
            seen.add(entry_row.entry_team)
            _refuse(min(entry_row.points, entry_row.goals_for, entry_row.disciplinary_points) < 0,
                    "group_row_negative", f"{entry_row.entry_team} has a negative entry_row value")
        ranked[group_name] = sorted(rows, key=_rank_key)
    qualifiers = [Qualifier(row.entry_team, group_name, rank, "group",
                            row.points, row.goal_difference)
                  for group_name in sorted(ranked)
                  for rank, row in enumerate(ranked[group_name][:top_per_group], start=1)]
    candidates = sorted(((name, ranked[name][top_per_group]) for name in ranked),
                        key=lambda pair: (_rank_key(pair[1]), pair[0])
                        ) if best_runners_up else []
    qualifiers.extend(Qualifier(row.entry_team, group_name, top_per_group + 1,
                                "best_runner_up", row.points, row.goal_difference)
                      for group_name, row in candidates[:best_runners_up])
    return tuple(qualifiers)
