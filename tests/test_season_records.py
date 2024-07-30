"""Record book: all-time scorers, streaks and title history."""

import random

from seasonline.errors import InputError
from seasonline.season_records import (
    PlayerSeasonLine,
    record_book,
    title_history,
)
from tests.factories import assert_refusals


def _line(player: str, order: int, goals: int, apps: int,
          team: str = "Alpha") -> PlayerSeasonLine:
    return PlayerSeasonLine(player, order, f"S{order}", team, goals, apps)


def test_record_book_exact_ranking_and_streak() -> None:
    book = record_book([
        _line("Ada", 1, 10, 20), _line("Ada", 2, 12, 20),
        _line("Ada", 3, 0, 5), _line("Ada", 4, 8, 15, team="Beta"),
        _line("Bo", 1, 15, 20), _line("Bo", 2, 15, 25),
        _line("Cy", 4, 30, 40),
    ])
    assert [line.record_player for line in book] == ["Cy", "Bo", "Ada"]
    ada = book[2]
    assert (ada.record_goals, ada.record_appearances,
            ada.record_seasons) == (30, 60, 4)
    assert ada.record_goals_per_appearance_bp == 5000
    assert (ada.record_best_season_label,
            ada.record_best_season_goals) == ("S2", 12)
    assert ada.record_scoring_streak == 2
    assert ada.record_teams == ("Alpha", "Beta")
    assert record_book([_line("Ada", 1, 1, 1)], limit=1)[0].record_goals == 1


def test_title_history_streaks_and_refusals() -> None:
    titles = title_history([(1, "2023", "Alpha"), (2, "2024", "Alpha"),
                            (3, "2025", "Beta"), (4, "2026", "Alpha")])
    assert [(line.title_team, line.title_count,
             line.title_best_streak) for line in titles] == [
        ("Alpha", 3, 2), ("Beta", 1, 1)]
    assert titles[0].title_latest_label == "2026"
    record_cases = [
        ("record_lines_empty", lambda: record_book([])),
        ("record_duplicate_season", lambda: record_book(
            [_line("Ada", 1, 1, 1), _line("Ada", 1, 2, 2)])),
        ("title_duplicate_season", lambda: title_history(
            [(1, "2023", "Alpha"), (1, "2023", "Beta")])),
    ]
    assert_refusals(tuple(record_cases), InputError)


def test_record_book_totals_property() -> None:
    rng = random.Random(20270601)
    lines = [_line(f"P{player}", season, rng.randrange(20), 20)
             for player in range(8) for season in range(1, 6)]
    book = record_book(lines, limit=500)
    assert sum(line.record_goals for line in book) == sum(
        line.line_goals for line in lines)
    goals = [line.record_goals for line in book]
    assert goals == sorted(goals, reverse=True)
