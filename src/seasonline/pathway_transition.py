"""Next-season band transitions for youth pathway squads.

Judged at next season's cutoff, not today's: a player retained
this year may still graduate out next, and the board names the
destination band (or graduation) per player plus how many each
band keeps, so pathway planning sees the hole before registration
opens.  Bands are declared facts; nothing is inferred from names.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _trans_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import age_on

__all__ = ("BandFact", "TransitionBoard", "TransitionLine",
           "TransitionPlayer", "transition_board")


class BandFact(NamedTuple):
    """One age band: players at most ``band_max_age`` at cutoff."""

    band_name: str
    band_max_age: int


class TransitionPlayer(NamedTuple):
    """One registered youth player and their current band."""

    trans_player_id: int
    trans_name: str
    trans_born: date
    trans_current_band: str


class TransitionLine(NamedTuple):
    """Where one player lands at next season's cutoff."""

    trans_line_player_id: int
    trans_line_name: str
    trans_line_age_next: int
    trans_line_from_band: str
    trans_line_to_band: str | None
    trans_line_verdict: str


class TransitionBoard(NamedTuple):
    """Whole-squad transition picture for pathway planning."""

    trans_board_lines: tuple[TransitionLine, ...]
    trans_board_retained: int
    trans_board_moving_up: int
    trans_board_graduating: int
    trans_board_retention_basis_points: int
    trans_board_destination_counts: tuple[tuple[str, int], ...]


def transition_board(players: Sequence[TransitionPlayer],
                     bands: Sequence[BandFact], *,
                     next_cutoff: date) -> TransitionBoard:
    """Destination band per player at ``next_cutoff``.

    The youngest band whose ceiling still covers the player's
    age at the cutoff is the destination; a player older than
    every ceiling graduates out of the pathway entirely.
    """
    refuse_empty(players, "transition_no_players", "no players supplied for the transition board")
    refuse_empty(bands, "transition_no_bands", "no age bands declared for the transition board")
    ordered = sorted(bands, key=lambda band: band.band_max_age)
    ceilings = [band.band_max_age for band in ordered]
    _trans_bad(len(set(ceilings)) != len(ceilings),
               "transition_band_ceiling_duplicate",
               "two bands share one age ceiling")
    known = {band.band_name for band in ordered}
    lines: list[TransitionLine] = []
    destinations: dict[str, int] = {}
    retained = moving = graduating = 0
    for player in players:
        _trans_bad(player.trans_current_band not in known,
                   "transition_unknown_band",
                   f"player {player.trans_player_id} current band "
                   f"{player.trans_current_band!r} is not declared")
        age_next = age_on(player.trans_born, next_cutoff)
        destination = next((band.band_name for band in ordered
                            if age_next <= band.band_max_age), None)
        if destination is None:
            verdict = "graduating"
            graduating += 1
        elif destination == player.trans_current_band:
            verdict = "retained"
            retained += 1
        else:
            verdict = "moving_up"
            moving += 1
        if destination is not None:
            destinations[destination] = destinations.get(destination, 0) + 1
        lines.append(TransitionLine(
            trans_line_player_id=player.trans_player_id, trans_line_name=player.trans_name,
            trans_line_age_next=age_next, trans_line_from_band=player.trans_current_band,
            trans_line_to_band=destination, trans_line_verdict=verdict))
    lines.sort(key=lambda line: (line.trans_line_to_band is None,
                                 line.trans_line_age_next, line.trans_line_player_id))
    return TransitionBoard(
        trans_board_lines=tuple(lines), trans_board_retained=retained,
        trans_board_moving_up=moving, trans_board_graduating=graduating,
        trans_board_retention_basis_points=basis_points_of(
            retained + moving, len(players)),
        trans_board_destination_counts=tuple(
            (band.band_name, destinations.get(band.band_name, 0))
            for band in ordered))
