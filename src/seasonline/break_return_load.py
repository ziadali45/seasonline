"""Return-from-break load: window minutes plus travel burden.

A player who played two full internationals and travelled long
haul is not the same return risk as one who stayed on the
bench.  Declared window minutes, appearances and travel hours
combine into one burden score against declared thresholds;
the score formula is stated here, never hidden in a verdict.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _return_bad
from seasonline.errors import refuse_negative

__all__ = ("ReturnBoard", "ReturnLine", "ReturnPlayer", "return_board")

TRAVEL_MINUTES_PER_HOUR = 6
APPEARANCE_BURDEN_MINUTES = 15


class ReturnPlayer(NamedTuple):
    """One returning international's declared window burden."""

    ret_player_id: int
    ret_name: str
    ret_window_minutes: int
    ret_appearances: int
    ret_travel_hours: int
    ret_days_since_last_match: int


class ReturnLine(NamedTuple):
    """Burden score and verdict for one returning player."""

    return_line_player_id: int
    return_line_name: str
    return_line_burden_minutes: int
    return_line_verdict: str


class ReturnBoard(NamedTuple):
    """All returnees with the count needing managed minutes."""

    return_board_lines: tuple[ReturnLine, ...]
    return_board_managed: int
    return_board_rested: int


def burden_minutes(player: ReturnPlayer) -> int:
    """Minutes + travel + appearance burden, one stated formula."""
    return (player.ret_window_minutes
            + player.ret_travel_hours * TRAVEL_MINUTES_PER_HOUR
            + player.ret_appearances * APPEARANCE_BURDEN_MINUTES)


def return_board(players: Sequence[ReturnPlayer], *,
                 managed_threshold: int = 180,
                 rest_threshold: int = 240,
                 min_days_since_match: int = 2) -> ReturnBoard:
    """Managed-minutes verdict per returning player."""
    _return_bad(not players, "return_no_players",
                "no returning players supplied")
    _return_bad(rest_threshold < managed_threshold,
                "return_thresholds_inverted",
                "rest threshold sits below the managed threshold")
    lines: list[ReturnLine] = []
    managed = rested = 0
    for player in players:
        refuse_negative("return_count_negative",
                        f"player {player.ret_player_id}",
                        player.ret_window_minutes, player.ret_appearances,
                        player.ret_travel_hours,
                        player.ret_days_since_last_match)
        burden = burden_minutes(player)
        if burden >= rest_threshold or (
                player.ret_days_since_last_match < min_days_since_match
                and burden >= managed_threshold):
            verdict = "rest_recommended"
            rested += 1
        elif burden >= managed_threshold:
            verdict = "managed_minutes"
            managed += 1
        else:
            verdict = "full_training"
        lines.append(ReturnLine(player.ret_player_id, player.ret_name,
                                burden, verdict))
    lines.sort(key=lambda line: -line.return_line_burden_minutes)
    return ReturnBoard(tuple(lines), managed, rested)
