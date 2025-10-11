"""Festival-format rotation fairness for youngest pathways.

Festival days rotate short matches so every team meets varied
opponents and nobody sits out twice running.  Declared rounds
of pairings are judged for repeated opponents, bye fairness
and back-to-back rests -- the three ways a festival rota
quietly becomes unfair.
"""

from collections.abc import Sequence
from itertools import combinations
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _fest_bad

__all__ = ("FestivalBoard", "FestivalLine", "festival_board")


class FestivalLine(NamedTuple):
    """One team's festival experience across the rounds."""

    festival_line_team: str
    festival_line_matches: int
    festival_line_byes: int
    festival_line_repeat_opponents: int
    festival_line_back_to_back_byes: int
    festival_line_verdict: str


class FestivalBoard(NamedTuple):
    """All teams with the count needing a rota fix."""

    festival_board_lines: tuple[FestivalLine, ...]
    festival_board_rounds: int
    festival_board_action_needed: int


def festival_board(teams: Sequence[str],
                   rounds: Sequence[Sequence[tuple[str, str]]]) -> FestivalBoard:
    """Judge declared festival pairings round by round."""
    _fest_bad(len(teams) < 2, "festival_too_few_teams",
              "a festival needs at least two teams")
    refuse_empty(rounds, "festival_no_rounds", "no festival rounds declared")
    known = set(teams)
    _fest_bad(len(known) != len(teams), "festival_team_duplicate",
              "a festival team is declared twice")
    opponents: dict[str, list[str]] = {team: [] for team in teams}
    bye_rounds: dict[str, list[int]] = {team: [] for team in teams}
    for index, pairings in enumerate(rounds):
        playing: list[str] = []
        for home, away in pairings:
            _fest_bad(home == away, "festival_self_pairing",
                      f"team {home!r} is paired with itself")
            _fest_bad(home not in known or away not in known,
                      "festival_unknown_team",
                      f"pairing {home!r} v {away!r} names an unknown team")
            playing.extend((home, away))
            opponents[home].append(away)
            opponents[away].append(home)
        _fest_bad(len(set(playing)) != len(playing),
                  "festival_team_twice_in_round",
                  f"a team plays twice in round {index + 1}")
        for team in teams:
            if team not in playing:
                bye_rounds[team].append(index)
    lines: list[FestivalLine] = []
    action = 0
    for team in teams:
        faced = opponents[team]
        repeats = len(faced) - len(set(faced))
        back_to_back = sum(1 for first, second in
                           combinations(bye_rounds[team], 2)
                           if second == first + 1)
        if back_to_back:
            verdict = "back_to_back_byes"
        elif repeats:
            verdict = "repeat_opponents"
        elif not faced:
            verdict = "never_played"
        else:
            verdict = "fair_rotation"
        action += verdict != "fair_rotation"
        lines.append(FestivalLine(team, len(faced), len(bye_rounds[team]),
                                  repeats, back_to_back, verdict))
    lines.sort(key=lambda line: (line.festival_line_verdict == "fair_rotation",
                                 line.festival_line_team))
    return FestivalBoard(tuple(lines), len(rounds), action)
