"""Live adapters binding youth pathway engines to stored rows.

Approved registrations for the season are the squad being judged;
players are batch-loaded in one query however many teams field
them, and a player approved for two sides of the season (dual
registration) still appears once on the pathway board, because
ageing out is a property of the child, not of the registration.
Nothing here writes.
"""

from __future__ import annotations

from typing import Any

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    APPROVED_SEASON_REGISTRATIONS,
    FIXTURE_DIVISION_JOIN,
    FIXTURE_TEAMS_JOIN,
    FIXTURES_WITH_DIVISION,
    REGISTRATION_PLAYER_JOIN,
    REGISTRATION_PLAYER_NAME_JOIN,
    REGISTRATION_TEAM_JOIN,
    TEAM_DIVISION_JOIN,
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


DualBoardView = dict[str, object]


def season_dual_registration(repo: Repository, season_id: int, *,
                             as_of: str, combined_cap: int = 30,
                             senior_share_cap_bp: int = 6000) -> DualBoardView:
    """Dual youth/senior registrations in a season, judged at the caps.

    A player approved for two teams of the season is dual-registered
    when one side plays in a youth division (``max_age`` at most 18)
    and the other does not; two senior sides are a transfer problem,
    not a pathway, and stay off this board.  Appearances are match
    events in distinct fixtures per team, batch-counted for the
    whole season.  Consent reads from the youth registration.
    """
    from seasonline.reserve_pathway import DualEntry, dual_registration_board

    dual_season = repo.get("season", season_id)
    parse_date(as_of, field="as_of")
    dual_rows = repo.store.query(
        "SELECT r.player_id, p.full_name, r.team_id, t.name AS team_name,"
        " d.max_age, r.consent_recorded FROM registrations r"
        + REGISTRATION_PLAYER_NAME_JOIN + REGISTRATION_TEAM_JOIN
        + TEAM_DIVISION_JOIN + APPROVED_SEASON_REGISTRATIONS
        + " ORDER BY r.player_id, r.team_id", (int(dual_season["id"]),))
    appearance_rows = repo.store.query(
        "SELECT e.player_id, e.team_id,"
        " COUNT(DISTINCT e.fixture_id) AS appearances FROM match_events e"
        " JOIN fixtures f ON f.id = e.fixture_id" + FIXTURE_DIVISION_JOIN
        + " WHERE d.season_id = ? AND e.status != 'void' AND e.player_id IS NOT NULL"
        " GROUP BY e.player_id, e.team_id", (int(dual_season["id"]),))
    appearances = {(int(row["player_id"]), int(row["team_id"])):
                   int(row["appearances"]) for row in appearance_rows}
    by_player: dict[int, list[dict[str, Any]]] = {}
    for row in dual_rows:
        by_player.setdefault(int(row["player_id"]), []).append(row)
    dual_entries: list[DualEntry] = []
    for player_id, player_regs in sorted(by_player.items()):
        youth_regs = [row for row in player_regs
                      if row["max_age"] is not None and int(row["max_age"]) <= 18]
        senior_regs = [row for row in player_regs if row not in youth_regs]
        if len(youth_regs) != 1 or len(senior_regs) != 1:
            continue  # not exactly one youth and one senior side
        youth_reg, senior_reg = youth_regs[0], senior_regs[0]
        dual_entries.append(DualEntry(
            dual_player_id=player_id, dual_name=str(youth_reg["full_name"]),
            dual_youth_team=str(youth_reg["team_name"]),
            dual_senior_team=str(senior_reg["team_name"]),
            dual_youth_appearances=appearances.get(
                (player_id, int(youth_reg["team_id"])), 0),
            dual_senior_appearances=appearances.get(
                (player_id, int(senior_reg["team_id"])), 0),
            dual_consent_recorded=bool(youth_reg["consent_recorded"])))
    if not dual_entries:
        raise RefusalError("dual_no_registrations",
            f"season {season_id} has no dual youth/senior registrations")
    dual_board = dual_registration_board(
        dual_entries, combined_cap=combined_cap,
        senior_share_cap_bp=senior_share_cap_bp)
    entry_by_id = {entry.dual_player_id: entry for entry in dual_entries}
    return {"season_id": int(dual_season["id"]), "as_of": as_of,
            "combined_cap": combined_cap,
            "senior_share_cap_bp": senior_share_cap_bp,
            "clear": dual_board.dual_clear, "blocked": dual_board.dual_blocked,
            "clear_basis_points": dual_board.dual_clear_basis_points,
            "dual_players": [{
                "player_id": line.dual_line_player_id,
                "player": line.dual_line_name,
                "youth_team": entry_by_id[line.dual_line_player_id].dual_youth_team,
                "senior_team": entry_by_id[line.dual_line_player_id].dual_senior_team,
                "combined_appearances": line.dual_line_combined,
                "senior_basis_points": line.dual_line_senior_basis_points,
                "status": line.dual_line_status,
                "blockers": list(line.dual_line_blockers),
            } for line in dual_board.dual_lines]}


def season_exam_blackout(repo: Repository, season_id: int, *, as_of: str,
                         exam_starts_on: str, exam_ends_on: str,
                         buffer_days: int = 0) -> YouthPathwayBoard:
    """Youth fixtures landing in an exam blackout window.

    Youth divisions are those with ``max_age`` at most 18; fixtures
    from ``as_of`` onward in those divisions are judged against
    the declared exam window plus its buffer.
    """
    from seasonline.youth_calendar import (
        BlackoutWindow,
        YouthFixture,
        blackout_board,
    )

    blackout_season = repo.get("season", season_id)
    blackout_rows = repo.store.query(
        "SELECT f.id, d.name AS division, f.scheduled_on,"
        " h.name AS home_name, a.name AS away_name" + FIXTURES_WITH_DIVISION
        + FIXTURE_TEAMS_JOIN
        + " WHERE d.season_id = ? AND d.max_age IS NOT NULL AND d.max_age <= 18"
        " AND f.scheduled_on >= ? AND f.status IN"
        " ('scheduled', 'confirmed', 'postponed') ORDER BY f.scheduled_on, f.id",
        (int(blackout_season["id"]), parse_date(as_of, field="as_of").isoformat()))
    if not blackout_rows:
        raise RefusalError("blackout_no_youth_fixtures",
            f"season {season_id} has no youth fixtures from {as_of}")
    board = blackout_board(
        [YouthFixture(youth_fixture_id=int(row["id"]),
                      youth_division=str(row["division"]),
                      youth_on=parse_date(str(row["scheduled_on"])),
                      youth_home=str(row["home_name"]),
                      youth_away=str(row["away_name"]))
         for row in blackout_rows],
        [BlackoutWindow(window_name="Exams",
                        window_starts_on=parse_date(exam_starts_on,
                                                    field="exam_starts_on"),
                        window_ends_on=parse_date(exam_ends_on,
                                                  field="exam_ends_on"))],
        buffer_days=buffer_days)
    names = {int(row["id"]): (str(row["home_name"]), str(row["away_name"]))
             for row in blackout_rows}
    return {"season_id": int(blackout_season["id"]), "as_of": as_of,
            "exam_starts_on": exam_starts_on, "exam_ends_on": exam_ends_on,
            "buffer_days": buffer_days, "blocked": board.blackout_blocked,
            "clear": board.blackout_clear,
            "clear_basis_points": board.blackout_clear_basis_points,
            "fixtures": [{"fixture_id": line.blackout_fixture_id,
                          "scheduled_on": line.blackout_on.isoformat(),
                          "home": names[line.blackout_fixture_id][0],
                          "away": names[line.blackout_fixture_id][1],
                          "status": line.blackout_status,
                          "windows": list(line.blackout_windows)}
                         for line in board.blackout_lines]}
