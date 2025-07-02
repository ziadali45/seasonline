"""Live pathway-depth boards over stored registrations.

Bands are the season's own divisions carrying a declared
``max_age``; a division without one is not a pathway band and
its players are named as outside the pathway rather than
silently dropped.  Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board
from seasonline.errors import RefusalError
from seasonline.pathway_transition import (
    BandFact,
    TransitionPlayer,
    transition_board,
)
from seasonline.repository import Repository
from seasonline.timeutil import parse_date


def season_band_transition(repo: Repository, season_id: int, *, as_of: str,
                           cutoff_on: str | None = None) -> dict[str, object]:
    """Next-cutoff destination band per approved pathway player."""
    season, _as_of_day = repo.season_at(season_id, as_of)
    cutoff = parse_date(cutoff_on or str(season["ends_on"]), field="cutoff_on")
    bands = [BandFact(str(row["name"]), int(row["max_age"]))
             for row in repo.store.query(
                 "SELECT name, max_age FROM divisions WHERE season_id = ?"
                 " AND max_age IS NOT NULL ORDER BY max_age, id",
                 (season_id,))]
    if not bands:
        raise RefusalError("transition_no_bands_declared",
            f"season {season_id} has no division with a declared max_age")
    band_names = {band.band_name for band in bands}
    players: list[TransitionPlayer] = []
    outside = 0
    for row in repo.store.query(
            "SELECT r.player_id, p.full_name, p.date_of_birth, d.name AS division"
            " FROM registrations r JOIN players p ON p.id = r.player_id"
            " JOIN teams t ON t.id = r.team_id"
            " JOIN divisions d ON d.id = t.division_id"
            " WHERE r.season_id = ? AND r.status = 'approved'"
            " ORDER BY r.player_id", (season_id,)):
        if str(row["division"]) not in band_names:
            outside += 1
            continue
        players.append(TransitionPlayer(
            int(row["player_id"]), str(row["full_name"]),
            parse_date(str(row["date_of_birth"]), field="date_of_birth"),
            str(row["division"])))
    if not players:
        raise RefusalError("transition_no_pathway_players",
            f"season {season_id} has no approved players in a banded division")
    board = transition_board(players, bands, next_cutoff=cutoff)
    return season_board(
        season_id, as_of, cutoff_on=cutoff.isoformat(),
        players=len(board.trans_board_lines),
        retained=board.trans_board_retained,
        moving_up=board.trans_board_moving_up,
        graduating=board.trans_board_graduating,
        outside_pathway=outside,
        retention_basis_points=board.trans_board_retention_basis_points,
        destinations=[{"band": name, "players": count}
                      for name, count in board.trans_board_destination_counts],
        lines=board_lines(board.trans_board_lines,
            ("player", "trans_line_name"),
            ("age_at_cutoff", "trans_line_age_next"),
            ("from_band", "trans_line_from_band"),
            ("to_band", "trans_line_to_band"),
            ("verdict", "trans_line_verdict")))
