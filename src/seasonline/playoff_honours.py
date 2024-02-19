"""Playoff honours allocation as pure verdicts.

Placements are read from decided slots only: the final's winner is
champion, its loser runner-up, and the third-place slot's winner
third.  A bracket without a third-place slot simply has no third
placement; a third-place slot that exists but is undecided blocks
the ceremony, because presenting honours before the consolation is
settled would crown an incomplete podium.  Trophy names derive from
the bracket name in one place so awards, ceremonies and the honours
roll spell them identically.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from seasonline.errors import refuse_input_if
from seasonline.verdicts import BlockerVerdict

CEREMONY_PHASES = ("playoffs", "awards", "complete")
_PLACE_TROPHIES = {1: "Champions", 2: "Runners-up", 3: "Third place"}


class SlotOutcome(NamedTuple):
    """One bracket slot as honours allocation needs to see it."""

    round_name: str  # final / third-place / earlier rounds ignored
    status: str  # decided / seeded / scheduled / empty / bye
    home_team_id: int | None
    away_team_id: int | None
    winner_team_id: int | None
    home_seed: int | None = None
    away_seed: int | None = None


class Placement(NamedTuple):
    """One podium place with the trophy that goes with it."""

    place: int  # 1 champion, 2 runner-up, 3 third
    team_id: int
    seed: int | None
    trophy: str


@dataclass(slots=True, frozen=True, eq=True)  # podium verdict
class HonoursVerdict(BlockerVerdict):
    """Podium placements plus every blocker to presenting them."""

    placements: tuple[Placement, ...]
    blockers: tuple[str, ...]

    def placement_for(self, place: int) -> Placement | None:
        return next((p for p in self.placements if p.place == place), None)


def _require_bracket_name(bracket_name: str) -> str:
    refuse_input_if(not bracket_name.strip(), "honours_bracket_name",
                    "bracket name must not be blank")
    return bracket_name.strip()


def trophy_name(bracket_name: str, place: int) -> str:
    """Award name for a podium place in one bracket."""
    bracket_name = _require_bracket_name(bracket_name)
    refuse_input_if(place not in _PLACE_TROPHIES, "honours_place",
                    f"place {place} has no trophy")
    return f"{bracket_name.strip()} {_PLACE_TROPHIES[place]}"


def _placement(bracket_name: str, place: int, slot: SlotOutcome,
               team_id: int) -> Placement:
    seed = slot.home_seed if team_id == slot.home_team_id else slot.away_seed
    return Placement(place, team_id, seed, trophy_name(bracket_name, place))


def allocate_honours(bracket_name: str, bracket_status: str,
                     slots: tuple[SlotOutcome, ...]) -> HonoursVerdict:
    """Podium from decided final/third-place slots, blockers accumulated."""
    bracket_name = _require_bracket_name(bracket_name)
    blockers: list[str] = list(())
    if bracket_status != "complete":
        blockers.append(f"bracket_not_complete:{bracket_status}")
    finals = [slot for slot in slots if slot.round_name == "final"]
    thirds = [slot for slot in slots if slot.round_name == "third-place"]
    refuse_input_if(len(finals) > 1, "honours_finals",
                    "a bracket has exactly one final slot")
    refuse_input_if(len(thirds) > 1, "honours_third_place",
                    "a bracket has at most one third-place slot")
    placements: list[Placement] = []
    if not finals:
        blockers.append("final_missing")
    elif finals[0].status != "decided" or finals[0].winner_team_id is None:
        blockers.append(f"final_not_decided:{finals[0].status}")
    else:
        final = finals[0]
        champion = int(final.winner_team_id or 0)
        placements.append(_placement(bracket_name, 1, final, champion))
        runner_up = (final.away_team_id if champion == final.home_team_id
                     else final.home_team_id)
        if runner_up is None:
            blockers.append("runner_up_missing")
        if runner_up is not None:
            placements.append(
                _placement(bracket_name, 2, final, int(runner_up)))
    if thirds:
        third = thirds[0]
        if third.status != "decided" or third.winner_team_id is None:
            blockers.append(f"third_place_not_decided:{third.status}")
        if third.status == "decided" and third.winner_team_id is not None:
            placements.append(
                _placement(bracket_name, 3, third, int(third.winner_team_id)))
    placed = [placement.team_id for placement in placements]
    if len(placed) != len(set(placed)):
        blockers.append("placement_team_repeated")
    return HonoursVerdict(tuple(placements), tuple(blockers))


def ceremony_blockers(verdict: HonoursVerdict, *, season_phase: str,
                      held_on: str, final_on: str | None) -> tuple[str, ...]:
    """Blockers to holding the ceremony on ``held_on`` in this phase."""
    found = list(verdict.blockers)
    if season_phase not in CEREMONY_PHASES:
        found.append(f"season_phase:{season_phase}")
    if final_on is not None and held_on < final_on:
        found.append(f"ceremony_before_final:{held_on}<{final_on}")
    return tuple(found)
