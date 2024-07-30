"""Form windows, head-to-head mini-tables and run-in strength.

Split from ``standings_outlook`` at the form seam: zone certainty
and magic numbers stay there, while recent-form points, tied-group
mini-leagues, remaining counts and schedule strength live here.
``standings_outlook`` re-exports the public names.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from seasonline.errors import require_input as _outlook_check
from seasonline.standings_projection import (
    DEFAULT_SCORING,
    ProjectionRow,
    ProjectionScoring,
    row_index,
    subject_row,
)


@dataclass(frozen=True, slots=True)  # recent-results window summary
class FormWindow:
    """Points per match stays a Fraction so 7-from-4 never prints as 1.75."""

    played: int  # results inside the window, capped by availability
    wins: int  # victories inside the window
    draws: int  # stalemates inside the window
    losses: int  # defeats inside the window
    points: int  # points those results earned under the scoring rules
    points_per_match: Fraction  # exact average, zero for an empty window


@dataclass(frozen=True, slots=True)  # one line of a head-to-head mini-table
class MiniLine:
    """Only fixtures between tied-group members count toward these numbers."""

    team_id: int  # member of the tied group
    played: int  # fixtures against other group members
    won: int  # mini-league victories
    drawn: int  # mini-league stalemates
    lost: int  # mini-league defeats
    scored: int  # scores for within the group
    conceded: int  # scores against within the group
    points: int  # mini-league points under the scoring rules

    @property  # mini-league goal difference
    def mini_difference(self) -> int:
        """Mini-league score difference, the second ordering key."""
        return self.scored - self.conceded


@dataclass(frozen=True, slots=True)  # difficulty of the run-in still to come
class ScheduleStrength:
    """Average opponent points is exact; hardest breaks ties by team id."""

    team_id: int  # side whose remaining schedule is measured
    opponents: tuple[int, ...]  # opponent per remaining fixture, in order
    total_opponent_points: int  # summed current points of those opponents
    average_opponent_points: Fraction  # exact mean, zero with no fixtures
    hardest_opponent_id: int | None  # most points, lowest id on a tie
    easiest_opponent_id: int | None  # fewest points, lowest id on a tie


def _require_pair(home_id: int, away_id: int, context: str) -> None:
    """Refuse a self-fixture in the ``context`` fixture list."""
    _outlook_check(home_id != away_id, "proj_self_fixture",
                   f"team {home_id} cannot play itself ({context})")


def form_window_points(results: Sequence[str], window: int,
                       scoring: ProjectionScoring = DEFAULT_SCORING) -> FormWindow:
    """Points from the most recent ``window`` W/D/L results, oldest first.

    A window longer than the history covers the whole history; an unknown
    symbol is refused rather than scored as a defeat.
    """
    _outlook_check(window >= 1, "proj_window_range", f"window {window} must be positive")
    recent = list(results)[-window:]
    values = {"W": scoring.win, "D": scoring.draw, "L": scoring.loss}
    for symbol in recent:
        _outlook_check(symbol in values, "proj_form_symbol", f"result {symbol!r} is not W, D or L")
    earned = sum(values[symbol] for symbol in recent)
    average = Fraction(earned, len(recent)) if recent else Fraction(0)
    return FormWindow(len(recent), recent.count("W"), recent.count("D"), recent.count("L"),
                      earned, average)


def head_to_head_order(rows: Sequence[ProjectionRow],
                       results: Sequence[tuple[int, int, int, int]],
                       scoring: ProjectionScoring = DEFAULT_SCORING) -> tuple[MiniLine, ...]:
    """Order a tied group by its mini-league, then overall tiebreaks.

    ``results`` are (home, away, home score, away score); fixtures against
    sides outside the group are ignored.  Ordering: mini points, mini
    difference, mini scored, overall difference, overall scored, fewer
    disciplinary, name, id.
    """
    group = row_index(rows)
    _outlook_check(len(rows) >= 2, "proj_tied_group", "a head-to-head group needs two teams")
    tally = {team_id: [0, 0, 0, 0, 0, 0, 0] for team_id in group}
    for home_id, away_id, home_score, away_score in results:
        _outlook_check(home_score >= 0 and away_score >= 0, "proj_score_negative",
               f"score {home_score}-{away_score} cannot be negative")
        _require_pair(home_id, away_id, "head-to-head")
        if home_id in tally and away_id in tally:
            home, away = tally[home_id], tally[away_id]
            home[0] += 1
            away[0] += 1
            home[4] += home_score
            home[5] += away_score
            away[4] += away_score
            away[5] += home_score
            outcome = (home_score > away_score) - (home_score < away_score)
            home[1 if outcome > 0 else 3 if outcome < 0 else 2] += 1
            away[3 if outcome > 0 else 1 if outcome < 0 else 2] += 1
            home[6] += scoring.win if outcome > 0 else scoring.loss if outcome < 0 else scoring.draw
            away[6] += scoring.loss if outcome > 0 else scoring.win if outcome < 0 else scoring.draw
    lines = [MiniLine(t, c[0], c[1], c[2], c[3], c[4], c[5], c[6]) for t, c in tally.items()]
    return tuple(sorted(lines, key=lambda line: (
        -line.points, -line.mini_difference, -line.scored, -group[line.team_id].difference,
        -group[line.team_id].scored, group[line.team_id].disciplinary,
        group[line.team_id].name, line.team_id)))


def remaining_counts(fixtures: Sequence[tuple[int, int]],
                     team_ids: Sequence[int]) -> tuple[tuple[int, int], ...]:
    """Remaining-fixture count per listed team, in the order listed.

    Fixtures naming an unlisted side are refused: a count built from a
    partial fixture list would understate somebody's ceiling.
    """
    _outlook_check(bool(team_ids) and len(set(team_ids)) == len(team_ids), "proj_team_list",
           "team ids must be non-empty and unique")
    counts = dict.fromkeys(team_ids, 0)
    for home_id, away_id in fixtures:
        _require_pair(home_id, away_id, "remaining counts")
        for side in (home_id, away_id):
            _outlook_check(side in counts, "proj_fixture_unknown", f"fixture names team {side}")
            counts[side] += 1
    return tuple((team_id, counts[team_id]) for team_id in team_ids)


def strength_of_schedule(rows: Sequence[ProjectionRow],
                         remaining_fixtures: Sequence[tuple[int, int]],
                         team_id: int) -> ScheduleStrength:
    """Current-points strength of one side's remaining opponents.

    Repeat meetings count once per fixture.  An empty run-in averages zero
    and names no hardest opponent rather than inventing one.
    """
    table = row_index(rows)
    subject_row(table, team_id)
    opponents: list[int] = []
    for home_id, away_id in remaining_fixtures:
        _require_pair(home_id, away_id, "strength of schedule")
        for participant in (home_id, away_id):
            _outlook_check(participant in table, "proj_fixture_unknown",
                           f"fixture names team {participant}")
        if home_id == team_id:
            opponents.append(away_id)
        elif away_id == team_id:
            opponents.append(home_id)
    points = [table[opponent].points for opponent in opponents]
    hardest = min(opponents, key=lambda o: (-table[o].points, o), default=None)
    easiest = min(opponents, key=lambda o: (table[o].points, o), default=None)
    average = Fraction(sum(points), len(points)) if points else Fraction(0)
    return ScheduleStrength(team_id, tuple(opponents), sum(points), average, hardest, easiest)
