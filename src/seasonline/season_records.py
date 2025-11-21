"""Honours and record book across archived seasons.

History is read across seasons, never inside one: all-time
scorers and appearance makers sum every archived season line,
streaks count consecutive seasons (by explicit season order)
with a goal or a title, and a player's best season stays named
beside the total so one extraordinary year cannot hide inside
an aggregate.  Ties break on fewer appearances, then name.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _record_bad
from seasonline.errors import refuse_range
from seasonline.money import basis_points_of


class PlayerSeasonLine(NamedTuple):
    """One player's archived season: goals and appearances."""

    line_player: str
    line_season_order: int
    line_season_label: str
    line_team: str
    line_goals: int
    line_appearances: int


class RecordLine(NamedTuple):
    """One player's all-time record-book entry."""

    record_player: str
    record_seasons: int
    record_goals: int
    record_appearances: int
    record_goals_per_appearance_bp: int
    record_best_season_label: str
    record_best_season_goals: int
    record_scoring_streak: int
    record_teams: tuple[str, ...]


class TitleLine(NamedTuple):
    """One team's championship history across archived seasons."""

    title_team: str
    title_count: int
    title_season_labels: tuple[str, ...]
    title_best_streak: int
    title_latest_label: str


def _longest_run(orders: Sequence[int]) -> int:
    """Longest run of consecutive season orders in a sorted list."""
    longest = current = 0
    previous: int | None = None
    for order in sorted(set(orders)):
        current = current + 1 if previous is not None and order == previous + 1 else 1
        longest = max(longest, current)
        previous = order
    return longest


def record_book(lines: Sequence[PlayerSeasonLine], *,
                limit: int = 10) -> tuple[RecordLine, ...]:
    """All-time scorers across archived seasons, best first.

    Ranking is goals, then fewer appearances (the same goals in
    fewer games ranks higher), then name.  ``limit`` cuts the
    published book; the full history still judges streaks.
    """
    _record_bad(not lines, "record_lines_empty",
                "at least one archived season line is required")
    refuse_range(limit, 1, 500, 'record_limit', 'record book limit')
    _record_bad(any(not line.line_player.strip()
                    or not line.line_team.strip()
                    or not line.line_season_label.strip()
                    for line in lines), "record_names",
                "player, team and season label must be non-blank")
    _record_bad(any(line.line_goals < 0 or line.line_appearances < 0
                    or line.line_goals > 10 * max(line.line_appearances, 1)
                    for line in lines), "record_counts",
                "goals and appearances must be plausible counts")
    seen = [(line.line_player, line.line_season_order) for line in lines]
    _record_bad(len(set(seen)) != len(seen), "record_duplicate_season",
                "a player has one line per archived season")
    by_player: dict[str, list[PlayerSeasonLine]] = {}
    for season_line in lines:
        by_player.setdefault(season_line.line_player, []).append(season_line)
    record_lines: list[RecordLine] = []
    for player_name, player_lines in by_player.items():
        goals = sum(item.line_goals for item in player_lines)
        appearances = sum(item.line_appearances for item in player_lines)
        best = max(player_lines, key=lambda item: (
            item.line_goals, -item.line_season_order))
        record_lines.append(RecordLine(
            record_player=player_name, record_seasons=len(player_lines),
            record_goals=goals, record_appearances=appearances,
            record_goals_per_appearance_bp=basis_points_of(goals, appearances),
            record_best_season_label=best.line_season_label,
            record_best_season_goals=best.line_goals,
            record_scoring_streak=_longest_run(
                [item.line_season_order for item in player_lines
                 if item.line_goals > 0]),
            record_teams=tuple(sorted(
                {item.line_team for item in player_lines}))))
    record_lines.sort(key=lambda line: (-line.record_goals,
                                        line.record_appearances,
                                        line.record_player))
    return tuple(record_lines[:limit])


def title_history(champions: Sequence[tuple[int, str, str]],
                  ) -> tuple[TitleLine, ...]:
    """Championship counts and streaks from (order, label, team) rows."""
    _record_bad(not champions, "title_history_empty",
                "at least one archived champion is required")
    orders = [order for order, _label, _team in champions]
    _record_bad(len(set(orders)) != len(orders), "title_duplicate_season",
                "an archived season has one champion")
    _record_bad(any(not label.strip() or not title_team.strip()
                    for _order, label, title_team in champions), "title_names",
                "champion season label and team must be non-blank")
    by_team: dict[str, list[tuple[int, str]]] = {}
    for order, label, title_team in champions:
        by_team.setdefault(title_team, []).append((order, label))
    title_lines = [TitleLine(
        title_team=title_team, title_count=len(wins),
        title_season_labels=tuple(label for _order, label in sorted(wins)),
        title_best_streak=_longest_run([order for order, _label in wins]),
        title_latest_label=max(wins)[1])
        for title_team, wins in by_team.items()]
    return tuple(sorted(title_lines, key=lambda line: (
        -line.title_count, -line.title_best_streak, line.title_team)))
