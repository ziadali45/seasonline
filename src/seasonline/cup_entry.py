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


class DrawTie(NamedTuple):
    """One preliminary tie: higher seed hosts the lower seed."""

    tie_number: int
    tie_home_team_id: int
    tie_home_name: str
    tie_home_rank: int
    tie_away_team_id: int
    tie_away_name: str
    tie_away_rank: int
    tie_rank_gap: int


class DrawGroup(NamedTuple):
    """One group drawn one-per-pot, in pot order."""

    group_number: int
    group_team_ids: tuple[int, ...]
    group_names: tuple[str, ...]
    group_rank_sum: int


def preliminary_draw(field: EntryField) -> tuple[DrawTie, ...]:
    """Pair preliminary sides strongest against weakest.

    The bye allocation decides who rests; the rest pair best seed
    against worst seed, second-best against second-worst, so the
    strongest preliminary side meets the weakest -- the standard
    protection a seeded draw promises.  The higher seed hosts.
    """
    allocation = bye_allocation(field)
    playing = [line for line in _seeded_lines(field)
               if line.entry_team_id in set(allocation.bye_preliminary_team_ids)]
    ties: list[DrawTie] = []
    for tie_index in range(len(playing) // 2):
        home = playing[tie_index]
        away = playing[len(playing) - 1 - tie_index]
        ties.append(DrawTie(
            tie_number=tie_index + 1, tie_home_team_id=home.entry_team_id,
            tie_home_name=home.entry_name,
            tie_home_rank=home.entry_seed_rank or 0,
            tie_away_team_id=away.entry_team_id,
            tie_away_name=away.entry_name,
            tie_away_rank=away.entry_seed_rank or 0,
            tie_rank_gap=(away.entry_seed_rank or 0)
            - (home.entry_seed_rank or 0)))
    return tuple(ties)


def pot_group_draw(field: EntryField, *, group_count: int) -> tuple[DrawGroup, ...]:
    """Snake one-per-pot groups from ``group_count`` pots.

    Pot one deals left to right, pot two right to left, alternating,
    so group rank sums stay near-equal instead of stacking every
    strong second seed behind the top seed.  The field must divide
    exactly into groups; a remainder refuses rather than leaving a
    short group to discover at the draw.
    """
    _entry_bad(not 2 <= group_count <= 16, "cup_group_count",
               "group count must lie in 2..16")
    draw_seeded = _seeded_lines(field)
    _entry_bad(not draw_seeded, "cup_groups_no_field",
               "no eligible entrants to draw into groups")
    _entry_bad(len(draw_seeded) % group_count != 0, "cup_groups_remainder",
               f"{len(draw_seeded)} teams do not divide into {group_count} groups")
    pots = seeding_pots(field, pot_count=len(draw_seeded) // group_count)
    rank_of = {line.entry_team_id: line.entry_seed_rank or 0
               for line in draw_seeded}
    grouped: list[list[tuple[int, str]]] = [[] for _ in range(group_count)]
    for pot in pots:
        order = range(group_count) if pot.pot_number % 2 == 1 else range(
            group_count - 1, -1, -1)
        for group_index, team_id, name in zip(order, pot.pot_team_ids,
                                              pot.pot_names, strict=True):
            grouped[group_index].append((team_id, name))
    return tuple(DrawGroup(
        group_number=index + 1,
        group_team_ids=tuple(team_id for team_id, _ in members),
        group_names=tuple(name for _, name in members),
        group_rank_sum=sum(rank_of[team_id] for team_id, _ in members))
        for index, members in enumerate(grouped))
