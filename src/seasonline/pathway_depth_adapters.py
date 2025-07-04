"""Live pathway-depth boards over stored registrations.

Bands are the season's own divisions carrying a declared
``max_age``; a division without one is not a pathway band and
its players are named as outside the pathway rather than
silently dropped.  Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board, team_board
from seasonline.errors import RefusalError
from seasonline.pathway_parity import CategoryFact, parity_board
from seasonline.pathway_transition import (
    BandFact,
    TransitionPlayer,
    transition_board,
)
from seasonline.repository import Repository
from seasonline.squad_age_balance import balance_board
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


def season_pathway_parity(repo: Repository, season_id: int, *, as_of: str,
                          tolerance_bp: int = 200) -> dict[str, object]:
    """Division shares of players/fixtures against equal-share parity.

    Categories are the season's divisions as stored; the target
    is the equal share across them, declared in the board, so a
    division with teams but no fixtures reads as the gap it is.
    """
    repo.season_at(season_id, as_of)
    rows = repo.store.query(
        "SELECT d.name AS division,"
        " (SELECT COUNT(*) FROM teams t WHERE t.division_id = d.id"
        "  AND t.status = 'active') AS teams,"
        " (SELECT COUNT(*) FROM registrations r"
        "  JOIN teams t ON t.id = r.team_id"
        "  WHERE t.division_id = d.id AND r.season_id = d.season_id"
        "  AND r.status = 'approved') AS players,"
        " (SELECT COUNT(*) FROM fixtures f WHERE f.division_id = d.id"
        "  AND f.status IN ('scheduled', 'confirmed', 'played')) AS fixtures"
        " FROM divisions d WHERE d.season_id = ? ORDER BY d.tier, d.id",
        (season_id,))
    if not rows:
        raise RefusalError("parity_no_divisions",
            f"season {season_id} has no divisions for parity")
    target = 10000 // len(rows)
    board = parity_board(
        [CategoryFact(str(row["division"]), int(row["teams"]),
                      int(row["players"]), int(row["fixtures"]), target)
         for row in rows],
        tolerance_bp=tolerance_bp)
    return season_board(
        season_id, as_of, tolerance_bp=tolerance_bp,
        target_basis_points=target,
        total_players=board.parity_board_total_players,
        total_fixtures=board.parity_board_total_fixtures,
        below_target=board.parity_board_below_target,
        lines=board_lines(board.parity_board_lines,
            ("division", "parity_line_name"),
            ("teams", "parity_line_teams"),
            ("players", "parity_line_players"),
            ("fixtures", "parity_line_fixtures"),
            ("player_share_bp", "parity_line_player_share_bp"),
            ("fixture_share_bp", "parity_line_fixture_share_bp"),
            ("gap_bp", "parity_line_gap_bp"),
            ("verdict", "parity_line_verdict")))


def team_age_balance(repo: Repository, team_id: int, *, season_id: int,
                     as_of: str, quota_per_year: int | None = None,
                     oldest_share_cap_bp: int = 5000) -> dict[str, object]:
    """Squad age shape against the division's declared age band."""
    team, division, _season = repo.team_context(team_id)
    repo.season_at(season_id, as_of)
    if division["min_age"] is None or division["max_age"] is None:
        raise RefusalError("balance_no_age_band",
            f"division {division['name']} declares no age band")
    years = list(range(int(division["min_age"]), int(division["max_age"]) + 1))
    quota = quota_per_year or -(-int(division["roster_max"]) // len(years))
    births = [parse_date(str(row["date_of_birth"]), field="date_of_birth")
              for row in repo.store.query(
                  "SELECT p.date_of_birth FROM registrations r"
                  " JOIN players p ON p.id = r.player_id"
                  " WHERE r.team_id = ? AND r.season_id = ?"
                  " AND r.status = 'approved' ORDER BY r.player_id",
                  (team_id, season_id))]
    if not births:
        raise RefusalError("balance_no_registered",
            f"team {team_id} has no approved registrations in season {season_id}")
    board = balance_board(births, as_of=parse_date(as_of, field="as_of"),
                          quotas={year: quota for year in years},
                          oldest_share_cap_bp=oldest_share_cap_bp)
    result = team_board(team_id, team["name"], season_id=season_id,
                        as_of=as_of, quota_per_year=quota,
                        squad=board.balance_board_squad,
                        outside_band=board.balance_board_outside_band,
                        oldest_year_share_bp=(
                            board.balance_board_oldest_year_share_bp),
                        verdict=board.balance_board_verdict)
    result["lines"] = board_lines(board.balance_board_lines,
        ("age", "balance_line_age"), ("players", "balance_line_players"),
        ("quota", "balance_line_quota"), ("share_bp", "balance_line_share_bp"),
        ("verdict", "balance_line_verdict"))
    return result
