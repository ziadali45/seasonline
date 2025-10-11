"""Academy minutes guarantees against declared promises.

Development contracts promise minutes; the board judges each
player's delivered minutes against the guarantee prorated to
the season share elapsed, naming shortfalls in minutes so
catch-up can be planned before the season ends.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _guarantee_bad

__all__ = ("GuaranteeBoard", "GuaranteeLine", "GuaranteePlayer",
           "guarantee_board")


class GuaranteePlayer(NamedTuple):
    """One player's promised and delivered minutes."""

    guarantee_player: str
    guarantee_promised_minutes: int
    guarantee_delivered_minutes: int
    guarantee_injured_weeks: int


class GuaranteeLine(NamedTuple):
    """Prorated guarantee verdict for one player."""

    guarantee_line_player: str
    guarantee_line_due_by_now: int
    guarantee_line_shortfall: int
    guarantee_line_verdict: str


class GuaranteeBoard(NamedTuple):
    """All players with behind-schedule count."""

    guarantee_lines: tuple[GuaranteeLine, ...]
    guarantee_behind: int


def guarantee_board(players: Sequence[GuaranteePlayer], *,
                    season_elapsed_bp: int,
                    injury_relief_bp_per_week: int = 200) -> GuaranteeBoard:
    """Delivered minutes against the prorated guarantee."""
    refuse_empty(players, "guarantee_no_players",
                 "no guaranteed players supplied")
    _guarantee_bad(not 0 <= season_elapsed_bp <= 10000,
                   "guarantee_elapsed_out_of_range",
                   "season elapsed share out of range")
    lines: list[GuaranteeLine] = []
    behind = 0
    for player in players:
        refuse_negative("guarantee_count_negative",
                        f"player {player.guarantee_player!r}",
                        player.guarantee_promised_minutes,
                        player.guarantee_delivered_minutes,
                        player.guarantee_injured_weeks)
        relief_bp = min(season_elapsed_bp,
                        player.guarantee_injured_weeks
                        * injury_relief_bp_per_week)
        due_bp = season_elapsed_bp - relief_bp
        due = player.guarantee_promised_minutes * due_bp // 10000
        shortfall = max(0, due - player.guarantee_delivered_minutes)
        verdict = ("behind_schedule" if shortfall
                   else "ahead" if player.guarantee_delivered_minutes > due
                   else "on_schedule")
        behind += verdict == "behind_schedule"
        lines.append(GuaranteeLine(player.guarantee_player, due,
                                   shortfall, verdict))
    lines.sort(key=lambda line: -line.guarantee_line_shortfall)
    return GuaranteeBoard(tuple(lines), behind)
