"""Cup draw pairings: preliminary ties and one-per-pot groups.

Split from ``cup_entry``: entry gates, seeding pots and bye
allocation stay there, while the draw itself -- strongest against
weakest in the preliminary round, snake-dealt groups from the
pots -- lives here.  Pure functions over the judged entry field;
``cup_entry`` re-exports these names lazily for its callers.
"""

from typing import NamedTuple

from seasonline.cup_entry import EntryField, _seeded_lines, bye_allocation, seeding_pots
from seasonline.errors import refuse_input_if as _entry_bad
from seasonline.errors import refuse_range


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
    refuse_range(group_count, 2, 16, 'cup_group_count', 'group count')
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
