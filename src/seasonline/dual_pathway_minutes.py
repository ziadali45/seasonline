"""Combined minutes for players registered in two pathways.

A youth player turning out for both an age band and a senior
side accumulates load in both; each competition alone can look
compliant while the combined week is not.  Minutes are declared
per pathway and judged combined against one declared cap.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _dual_bad
from seasonline.errors import refuse_negative
from seasonline.money import basis_points_of

__all__ = ("DualBoard", "DualLine", "DualPlayer", "dual_board")


class DualPlayer(NamedTuple):
    """One dual-registered player's minutes per pathway."""

    dual_player_id: int
    dual_name: str
    dual_youth_minutes: int
    dual_senior_minutes: int
    dual_youth_appearances: int
    dual_senior_appearances: int


class DualLine(NamedTuple):
    """Combined load verdict for one dual-registered player."""

    dual_line_player_id: int
    dual_line_name: str
    dual_line_combined_minutes: int
    dual_line_combined_appearances: int
    dual_line_senior_share_bp: int
    dual_line_minutes_over: int
    dual_line_verdict: str


class DualBoard(NamedTuple):
    """All dual-registered players with over-cap count."""

    dual_board_lines: tuple[DualLine, ...]
    dual_board_players: int
    dual_board_over_cap: int
    dual_board_senior_only: int


def dual_board(players: Sequence[DualPlayer], *, max_combined_minutes: int,
               max_combined_appearances: int) -> DualBoard:
    """Combined youth+senior load against declared caps."""
    _dual_bad(not players, "dual_no_players",
              "no dual-registered players supplied")
    _dual_bad(max_combined_minutes <= 0 or max_combined_appearances <= 0,
              "dual_cap_not_positive", "combined caps must be positive")
    lines: list[DualLine] = []
    over = senior_only = 0
    for player in players:
        refuse_negative("dual_count_negative",
                        f"player {player.dual_player_id}",
                        player.dual_youth_minutes, player.dual_senior_minutes,
                        player.dual_youth_appearances,
                        player.dual_senior_appearances)
        combined = player.dual_youth_minutes + player.dual_senior_minutes
        appearances = (player.dual_youth_appearances
                       + player.dual_senior_appearances)
        if combined > max_combined_minutes:
            verdict = "over_minutes_cap"
        elif appearances > max_combined_appearances:
            verdict = "over_appearances_cap"
        elif not player.dual_youth_minutes:
            verdict = "senior_only"
        else:
            verdict = "within_caps"
        over += verdict.startswith("over_")
        senior_only += verdict == "senior_only"
        lines.append(DualLine(
            player.dual_player_id, player.dual_name, combined, appearances,
            basis_points_of(player.dual_senior_minutes, combined)
            if combined else 0,
            max(0, combined - max_combined_minutes), verdict))
    lines.sort(key=lambda line: -line.dual_line_combined_minutes)
    return DualBoard(tuple(lines), len(players), over, senior_only)
