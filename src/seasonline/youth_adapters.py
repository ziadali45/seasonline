"""Live adapters binding youth pathway engines to stored rows.

Approved registrations for the season are the squad being judged;
players are batch-loaded in one query however many teams field
them, and a player approved for two sides of the season (dual
registration) still appears once on the pathway board, because
ageing out is a property of the child, not of the registration.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    APPROVED_SEASON_REGISTRATIONS,
    REGISTRATION_PLAYER_JOIN,
)
from seasonline.timeutil import parse_date
from seasonline.youth_pathway import PathwayPlayer, pathway_board

YouthPathwayBoard = dict[str, object]


def season_youth_pathway(repo: Repository, season_id: int, *, as_of: str,
                         min_age: int = 12, max_age: int = 13,
                         cutoff_on: str | None = None,
                         band_step: int = 2) -> YouthPathwayBoard:
    """Age-band pathway board for a season's approved youth players.

    The cutoff defaults to the season start; leagues whose charter
    cuts off on 1 September pass ``cutoff_on`` explicitly.  ``as_of``
    is the reading date and must not precede the cutoff -- a board
    read before its own cutoff would judge birthdays not yet
    reached as if the band were already settled.
    """
    pathway_season = repo.get("season", season_id)
    season_start = parse_date(str(pathway_season["starts_on"]), field="starts_on")
    season_end = parse_date(str(pathway_season["ends_on"]), field="ends_on")
    cutoff = (parse_date(cutoff_on, field="cutoff_on")
              if cutoff_on else season_start)
    pathway_reading_day = parse_date(as_of, field="as_of")
    if pathway_reading_day < cutoff:
        raise RefusalError("pathway_read_before_cutoff",
            f"as_of {as_of} precedes the band cutoff {cutoff.isoformat()}")
    pathway_rows = repo.store.query(
        "SELECT DISTINCT p.id AS player_id, p.full_name, p.date_of_birth"
        + REGISTRATION_PLAYER_JOIN
        + APPROVED_SEASON_REGISTRATIONS
        + " ORDER BY p.date_of_birth, p.id", (int(season_id),))
    if not pathway_rows:
        raise RefusalError("pathway_no_players",
            f"season {season_id} has no approved players to place in a band")
    board = pathway_board(
        [PathwayPlayer(pathway_player_id=int(row["player_id"]),
                       pathway_name=str(row["full_name"]),
                       pathway_born=parse_date(str(row["date_of_birth"]),
                                               field="date_of_birth"))
         for row in pathway_rows],
        cutoff_on=cutoff, season_start=season_start, season_end=season_end,
        min_age=min_age, max_age=max_age, band_step=band_step,
        youth_ceiling_age=max(18, max_age))
    return {"season_id": int(pathway_season["id"]), "as_of": as_of,
            "cutoff_on": cutoff.isoformat(), "min_age": min_age,
            "max_age": max_age, "band_step": band_step,
            "earliest_born": board.board_earliest_born.isoformat(),
            "latest_born": board.board_latest_born.isoformat(),
            "in_band": board.board_in_band,
            "ages_out_mid_season": board.board_ages_out_mid_season,
            "too_old": board.board_too_old, "too_young": board.board_too_young,
            "eligible_basis_points": board.board_eligible_basis_points,
            "players": [{
                "player_id": line.line_player_id, "player": line.line_name,
                "date_of_birth": line.line_born.isoformat(),
                "age_at_cutoff": line.line_age_at_cutoff,
                "category": line.line_category,
                "eligible_from": (line.line_eligible_from.isoformat()
                                  if line.line_eligible_from else None),
                "eligible_until": (line.line_eligible_until.isoformat()
                                   if line.line_eligible_until else None),
                "ages_out_on": line.line_ages_out_on.isoformat(),
                "next_band_max_age": line.line_next_band_max_age,
                "days_eligible": line.line_days_eligible,
            } for line in board.board_lines]}
