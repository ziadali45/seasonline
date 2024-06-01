"""Cup entry and draw planning: who may enter, and how pots seed.

Pure functions over caller-supplied entrants.  Entry is gated by
division tier (a cup open to tiers one to three refuses a tier-four
side by name, never by silently dropping it), squad registration
depth, and withdrawal state.  Seeding pots then rank the eligible
field so a draw can keep the strongest sides apart; every refusal
is typed and every ordering is deterministic on explicit keys.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _entry_bad
from seasonline.lazy_exports import make_lazy_getattr
from seasonline.money import basis_points_of


class CupEntrant(NamedTuple):
    """One team asking to enter the cup, with its league standing."""

    entrant_team_id: int
    entrant_name: str
    entrant_tier: int
    entrant_position: int
    entrant_registered_players: int
    entrant_withdrawn: bool = False


class EntryLine(NamedTuple):
    """Entry verdict for one entrant, blockers named in gate order."""

    entry_team_id: int
    entry_name: str
    entry_tier: int
    entry_eligible: bool
    entry_blockers: tuple[str, ...]
    entry_seed_rank: int | None


class EntryField(NamedTuple):
    """The judged field: eligible lines first, then the refused."""

    field_lines: tuple[EntryLine, ...]
    field_eligible: int
    field_refused: int
    field_eligible_basis_points: int
    field_tiers_present: tuple[int, ...]


def _checked_entrants(entrants: Sequence[CupEntrant]) -> tuple[CupEntrant, ...]:
    """Entrants as supplied, refusing blanks, duplicates and bad ranks."""
    _entry_bad(not entrants, "cup_entrants_empty",
               "at least one cup entrant is required")
    _entry_bad(any(entrant.entrant_team_id < 1 for entrant in entrants),
               "cup_entrant_team", "entrant team id must be positive")
    _entry_bad(any(not entrant.entrant_name.strip() for entrant in entrants),
               "cup_entrant_name", "entrant name must be non-blank")
    _entry_bad(any(not 1 <= entrant.entrant_tier <= 20 for entrant in entrants),
               "cup_entrant_tier", "entrant tier must lie in 1..20")
    _entry_bad(any(entrant.entrant_position < 1 for entrant in entrants),
               "cup_entrant_position", "entrant league position must be positive")
    _entry_bad(any(entrant.entrant_registered_players < 0 for entrant in entrants),
               "cup_entrant_squad", "registered players must not be negative")
    entrant_ids = [entrant.entrant_team_id for entrant in entrants]
    _entry_bad(len(set(entrant_ids)) != len(entrant_ids), "cup_entrant_duplicate",
               "a team enters the cup at most once")
    return tuple(entrants)


def cup_entry_field(entrants: Sequence[CupEntrant], *, min_tier: int = 1,
                    max_tier: int = 3,
                    min_registered_players: int = 11) -> EntryField:
    """Judge every entrant against the tier and squad gates.

    Gates accumulate in declaration order -- tier window, squad
    depth, withdrawal -- so a side failing two gates hears both.
    Eligible sides take seed ranks by tier, then league position,
    then name; refused sides carry ``entry_seed_rank`` None, never
    a rank they cannot use.  The tier window is inclusive both
    ends, matching how a cup charter names its divisions.
    """
    _entry_bad(not 1 <= min_tier <= 20, "cup_min_tier",
               "minimum cup tier must lie in 1..20")
    _entry_bad(not min_tier <= max_tier <= 20, "cup_max_tier",
               "maximum cup tier must lie at or above the minimum, within 1..20")
    _entry_bad(not 0 <= min_registered_players <= 60, "cup_min_squad",
               "minimum registered players must lie in 0..60")
    checked = _checked_entrants(entrants)
    judged: list[tuple[CupEntrant, tuple[str, ...]]] = []
    for entrant in checked:
        entry_blockers: list[str] = []
        if entrant.entrant_tier < min_tier:
            entry_blockers.append(f"tier_above_window:{entrant.entrant_tier}<{min_tier}")
        if entrant.entrant_tier > max_tier:
            entry_blockers.append(f"tier_below_window:{entrant.entrant_tier}>{max_tier}")
        if entrant.entrant_registered_players < min_registered_players:
            entry_blockers.append(
                f"squad_short:{entrant.entrant_registered_players}"
                f"/{min_registered_players}")
        if entrant.entrant_withdrawn:
            entry_blockers.append("withdrawn")
        judged.append((entrant, tuple(entry_blockers)))
    def seed_order(row: tuple[CupEntrant, tuple[str, ...]]) -> tuple[int, int, str]:
        return (row[0].entrant_tier, row[0].entrant_position, row[0].entrant_name)

    def entry_line(row: tuple[CupEntrant, tuple[str, ...]],
                   rank: int | None) -> EntryLine:
        entrant, blockers = row
        return EntryLine(entry_team_id=entrant.entrant_team_id,
                         entry_name=entrant.entrant_name,
                         entry_tier=entrant.entrant_tier,
                         entry_eligible=rank is not None,
                         entry_blockers=blockers, entry_seed_rank=rank)

    eligible = sorted((row for row in judged if not row[1]), key=seed_order)
    refused = sorted((row for row in judged if row[1]), key=seed_order)
    lines = [entry_line(row, rank) for rank, row in enumerate(eligible, start=1)]
    lines.extend(entry_line(row, None) for row in refused)
    return EntryField(
        field_lines=tuple(lines), field_eligible=len(eligible),
        field_refused=len(refused),
        field_eligible_basis_points=basis_points_of(len(eligible), len(checked)),
        field_tiers_present=tuple(sorted({entrant.entrant_tier
                                          for entrant, _ in eligible})))


def _seeded_lines(field: EntryField) -> list[EntryLine]:
    """Eligible lines in seed order; refused entrants never seed."""
    return [line for line in field.field_lines if line.entry_eligible]


class SeedingPot(NamedTuple):
    """One draw pot: a contiguous band of seed ranks."""

    pot_number: int
    pot_team_ids: tuple[int, ...]
    pot_names: tuple[str, ...]
    pot_best_rank: int
    pot_worst_rank: int


class ByeAllocation(NamedTuple):
    """Preliminary-round shape for a field that is not a power of two."""

    bye_field_size: int
    bye_bracket_size: int
    bye_count: int
    bye_team_ids: tuple[int, ...]
    bye_preliminary_ties: int
    bye_preliminary_team_ids: tuple[int, ...]


def seeding_pots(field: EntryField, *, pot_count: int = 4) -> tuple[SeedingPot, ...]:
    """Split the eligible field into near-equal pots by seed rank.

    Pots differ by at most one team, larger pots first, so a draw
    taking one side per pot never starves the last pot.  Refused
    entrants never enter a pot.  Asking for more pots than eligible
    teams refuses: an empty pot would break the one-per-pot draw
    the pots exist to serve.
    """
    _entry_bad(not 1 <= pot_count <= 16, "cup_pot_count",
               "pot count must lie in 1..16")
    seeded = _seeded_lines(field)
    _entry_bad(not seeded, "cup_pots_no_field",
               "no eligible entrants to seed into pots")
    _entry_bad(pot_count > len(seeded), "cup_pots_above_field",
               f"{pot_count} pots for {len(seeded)} eligible teams")
    base_size, larger = divmod(len(seeded), pot_count)
    pots: list[SeedingPot] = []
    cursor = 0
    for pot_index in range(pot_count):
        pot_size = base_size + (1 if pot_index < larger else 0)
        band = seeded[cursor:cursor + pot_size]
        cursor += pot_size
        pots.append(SeedingPot(
            pot_number=pot_index + 1,
            pot_team_ids=tuple(line.entry_team_id for line in band),
            pot_names=tuple(line.entry_name for line in band),
            pot_best_rank=band[0].entry_seed_rank or 0,
            pot_worst_rank=band[-1].entry_seed_rank or 0))
    return tuple(pots)


def bye_allocation(field: EntryField) -> ByeAllocation:
    """Byes to the next power of two, awarded to the top seeds.

    A field of ``n`` needs the smallest bracket of ``2^k >= n``;
    the ``2^k - n`` byes go to the highest seed ranks, and the
    remaining sides play ``(n - byes) / 2`` preliminary ties.  A
    field already a power of two has no byes and no preliminary
    round; a single eligible team is champion by walkover, with
    bracket size one and no ties at all.
    """
    bye_seeded = _seeded_lines(field)
    _entry_bad(not bye_seeded, "cup_byes_no_field",
               "no eligible entrants to allocate byes over")
    bracket_size = 1
    while bracket_size < len(bye_seeded):
        bracket_size *= 2
    bye_count = bracket_size - len(bye_seeded)
    preliminary = bye_seeded[bye_count:]
    return ByeAllocation(
        bye_field_size=len(bye_seeded), bye_bracket_size=bracket_size,
        bye_count=bye_count,
        bye_team_ids=tuple(line.entry_team_id for line in bye_seeded[:bye_count]),
        bye_preliminary_ties=len(preliminary) // 2,
        bye_preliminary_team_ids=tuple(line.entry_team_id
                                       for line in preliminary))


__getattr__ = make_lazy_getattr("seasonline.cup_draw",
    ("DrawGroup", "DrawTie", "pot_group_draw", "preliminary_draw"), __name__)
