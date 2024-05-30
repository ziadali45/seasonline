"""Live adapters binding transfer engines to stored rows.

Windows derive from the season itself: the registration window
is the summer window, and the winter window runs through January
of the season's closing year.  Nothing here writes; every board
is a verdict an operator reads before acting on a deal.
"""

from __future__ import annotations

from datetime import date

from seasonline.domain_eligibility import registration_window_dates
from seasonline.repository import Repository
from seasonline.timeutil import parse_date
from seasonline.window_planning import (
    TransferWindow,
    free_agent_eligibility,
    window_calendar,
)

TransferBoard = dict[str, object]


def _season_windows(season: dict[str, object]) -> list[TransferWindow]:
    """Registration window plus January of the closing year."""
    opens_on, closes_on = registration_window_dates(season)
    registration = TransferWindow(
        transfer_window_name="Registration", window_opens_on=opens_on,
        window_closes_on=closes_on)
    closing_year = parse_date(str(season["ends_on"]), field="ends_on").year
    winter = TransferWindow(
        transfer_window_name="Winter",
        window_opens_on=date(closing_year, 1, 1),
        window_closes_on=date(closing_year, 1, 31))
    windows = [registration]
    if winter.window_opens_on > registration.window_closes_on:
        windows.append(winter)
    return windows


def season_transfer_window(repo: Repository, season_id: int, *,
                           as_of: str) -> TransferBoard:
    """Window calendar for a season at ``as_of``, deals counted."""
    calendar_season = repo.get("season", season_id)
    calendar = window_calendar(_season_windows(calendar_season),
                               as_of=parse_date(as_of, field="as_of"))
    completed_deals = repo.store.scalar_int(
        "SELECT COUNT(*) FROM transfers WHERE season_id = ?"
        " AND status = 'completed'", (int(calendar_season["id"]),))
    return {"season_id": int(calendar_season["id"]), "as_of": as_of,
            "open_window": calendar.calendar_open_name,
            "next_opening": (calendar.calendar_next_opening.isoformat()
                             if calendar.calendar_next_opening else None),
            "days_to_next_opening": calendar.calendar_days_to_next_opening,
            "completed_transfers": completed_deals,
            "windows": [{"window": line.window_line_name,
                         "status": line.window_line_status,
                         "days_remaining": line.window_line_days_remaining,
                         "days_until_open": line.window_line_days_until_open}
                        for line in calendar.calendar_lines]}


def player_free_agent_check(repo: Repository, player_id: int, *,
                            season_id: int, as_of: str) -> TransferBoard:
    """Free-agent exception verdict for a player in a season.

    Release reads from the latest released registration (its
    eligible-until date, falling back to the registration date);
    an approved registration in the season means the player has
    already signed elsewhere and the exception is spent.
    """
    free_player = repo.get("player", player_id)
    free_season = repo.get("season", season_id)
    windows = _season_windows(free_season)
    released_row = repo.store.query_one(
        "SELECT eligible_until, registered_on FROM registrations"
        " WHERE player_id = ? AND season_id = ? AND status = 'released'"
        " ORDER BY id DESC LIMIT 1", (player_id, int(free_season["id"])))
    released_on = None
    if released_row:
        released_on = parse_date(
            str(released_row["eligible_until"] or released_row["registered_on"]),
            field="released_on")
    approved = repo.store.scalar_int(
        "SELECT COUNT(*) FROM registrations WHERE player_id = ?"
        " AND season_id = ? AND status = 'approved' LIMIT 1",
        (player_id, int(free_season["id"])))
    verdict = free_agent_eligibility(
        released_on=released_on,
        window_closes_on=windows[0].window_closes_on,
        as_of=parse_date(as_of, field="as_of"),
        registered_elsewhere=approved > 0)
    return {"player_id": player_id, "player": free_player["full_name"],
            "season_id": int(free_season["id"]), "as_of": as_of,
            "released_on": released_on.isoformat() if released_on else None,
            "eligible": verdict.free_agent_eligible,
            "blockers": list(verdict.free_agent_blockers),
            "days_since_release": verdict.free_agent_days_since_release}


def team_loan_board(repo: Repository, team_id: int, *, season_id: int,
                    as_of: str, max_in: int = 4, max_out: int = 8,
                    max_same_division_in: int = 2) -> TransferBoard:
    """Loan caps for a team, from transfers recorded as loans.

    A transfer whose reason is ``loan`` is a loan move; completed
    and approved loans touching the team count, direction from the
    team's side, same-division when both teams share a division.
    """
    from seasonline.loan_rules import LoanEntry, loan_limit_board

    loan_team = repo.get("team", team_id)
    loan_reading_day = parse_date(as_of, field="as_of")
    del loan_reading_day  # reading date validated, board is current-state
    loan_rows = repo.store.query(
        "SELECT p.full_name, tr.from_team_id, tr.to_team_id,"
        " ft.name AS from_name, tt.name AS to_name,"
        " ft.division_id AS from_division, tt.division_id AS to_division"
        " FROM transfers tr JOIN players p ON p.id = tr.player_id"
        " JOIN teams ft ON ft.id = tr.from_team_id"
        " JOIN teams tt ON tt.id = tr.to_team_id"
        " WHERE tr.season_id = ? AND tr.reason = 'loan'"
        " AND tr.status IN ('approved', 'completed')"
        " AND (tr.from_team_id = ? OR tr.to_team_id = ?)"
        " ORDER BY tr.id", (int(season_id), team_id, team_id))
    entries = [LoanEntry(
        loan_player=str(row["full_name"]),
        loan_direction="in" if int(row["to_team_id"]) == team_id else "out",
        loan_counterpart=str(row["from_name"] if int(row["to_team_id"]) == team_id
                             else row["to_name"]),
        loan_same_division=row["from_division"] == row["to_division"])
        for row in loan_rows]
    board = loan_limit_board(entries, club=str(loan_team["name"]),
                             max_in=max_in, max_out=max_out,
                             max_same_division_in=max_same_division_in)
    return {"team_id": team_id, "team": loan_team["name"],
            "season_id": int(season_id), "as_of": as_of,
            "loans_in": board.loan_in_count, "loans_out": board.loan_out_count,
            "same_division_in": board.loan_same_division_in,
            "verdict": board.loan_verdict, "blockers": list(board.loan_blockers),
            "loans": [{"player": entry.loan_player,
                       "direction": entry.loan_direction,
                       "counterpart": entry.loan_counterpart,
                       "same_division": entry.loan_same_division}
                      for entry in entries]}


def transfer_sell_on(repo: Repository, transfer_id: int, *,
                     resale_fee_cents: int, sell_on_bp: int,
                     basis: str = "profit") -> TransferBoard:
    """Sell-on due on a resale of a stored transfer's player."""
    from seasonline.transfer_clauses import sell_on_amount

    sell_transfer = repo.get("transfer", transfer_id)
    result = sell_on_amount(int(sell_transfer["fee_cents"]), resale_fee_cents,
                            sell_on_bp, basis=basis)
    return {"transfer_id": transfer_id, "basis": basis,
            "original_fee_cents": int(sell_transfer["fee_cents"]),
            "resale_fee_cents": resale_fee_cents, "sell_on_bp": sell_on_bp,
            "basis_cents": result.basis_cents, "due_cents": result.due_cents,
            "net_resale_cents": result.net_resale_cents}


def transfer_buy_back(repo: Repository, transfer_id: int, *,
                      seasons_elapsed: int, depreciation_bp: int,
                      floor_cents: int = 0,
                      premium_bp: int = 0) -> TransferBoard:
    """Buy-back clause price for a stored transfer at a season count."""
    from seasonline.transfer_clauses import buy_back_price

    buyback_transfer = repo.get("transfer", transfer_id)
    price = buy_back_price(int(buyback_transfer["fee_cents"]), seasons_elapsed,
                           depreciation_bp, floor_cents=floor_cents,
                           premium_bp=premium_bp)
    return {"transfer_id": transfer_id,
            "original_fee_cents": int(buyback_transfer["fee_cents"]),
            "seasons_elapsed": seasons_elapsed,
            "depreciation_bp": depreciation_bp, "floor_cents": floor_cents,
            "premium_bp": premium_bp, "buy_back_cents": price}


def player_training_compensation(repo: Repository, player_id: int, *,
                                 as_of: str, youth_years: int,
                                 senior_years: int, youth_rate_cents: int,
                                 senior_rate_cents: int,
                                 cap_cents: int | None = None) -> TransferBoard:
    """Training compensation for a player, age judged at ``as_of``."""
    from seasonline.timeutil import age_on
    from seasonline.transfer_clauses import training_compensation

    training_player = repo.get("player", player_id)
    born = parse_date(str(training_player["date_of_birth"]),
                      field="date_of_birth")
    age = age_on(born, parse_date(as_of, field="as_of"))
    result = training_compensation(
        age, youth_years, senior_years, youth_rate_cents=youth_rate_cents,
        senior_rate_cents=senior_rate_cents, cap_cents=cap_cents)
    return {"player_id": player_id, "player": training_player["full_name"],
            "as_of": as_of, "age_years": age, "eligible": result.eligible,
            "youth_cents": result.youth_cents,
            "senior_cents": result.senior_cents,
            "total_cents": result.total_cents}


def season_deadline_queue(repo: Repository, season_id: int, *,
                          deadline_on: str) -> TransferBoard:
    """Deadline-day deal queue for transfers requested that day.

    Gates read from stored rows: medical is a valid clearance,
    clearance is an approved registration at the selling team,
    paperwork is an effective date already recorded.  Deals
    requested earlier queue ahead within their readiness tier.
    """
    from seasonline.transfers_planning import deadline_day_queue

    queue_season = repo.get("season", season_id)
    deadline = parse_date(deadline_on, field="deadline_on")
    deal_rows = repo.store.query(
        "SELECT tr.id, tr.requested_on,"
        " EXISTS (SELECT 1 FROM medical_clearances m"
        "  WHERE m.player_id = tr.player_id AND m.status = 'valid') AS medical,"
        " EXISTS (SELECT 1 FROM registrations r"
        "  WHERE r.player_id = tr.player_id AND r.team_id = tr.from_team_id"
        "  AND r.season_id = tr.season_id AND r.status = 'approved') AS cleared,"
        " (tr.effective_on IS NOT NULL) AS paperwork"
        " FROM transfers tr WHERE tr.season_id = ? AND tr.requested_on <= ?"
        " AND tr.status IN ('requested', 'approved') ORDER BY tr.id",
        (int(queue_season["id"]), deadline.isoformat()))
    if not deal_rows:
        from seasonline.errors import RefusalError

        raise RefusalError("queue_no_deals",
                           f"season {season_id} has no deals by {deadline_on}")
    deals = [(str(row["id"]),
              (deadline - parse_date(str(row["requested_on"]),
                                     field="requested_on")).days * 1440,
              bool(row["medical"]), bool(row["cleared"]),
              bool(row["paperwork"])) for row in deal_rows]
    queue = deadline_day_queue(deals)
    return {"season_id": int(queue_season["id"]), "deadline_on": deadline_on,
            "ready": sum(1 for entry in queue if entry.status == "ready"),
            "blocked": sum(1 for entry in queue if entry.status == "blocked"),
            "deals": [{"transfer_id": int(entry.deal_id),
                       "position": entry.position, "status": entry.status,
                       "missing_gates": list(entry.missing_gates)}
                      for entry in queue]}


def team_registration_impact(repo: Repository, team_id: int, *,
                             season_id: int, squad_limit: int = 25,
                             homegrown_minimum: int = 8,
                             incoming_homegrown: bool = False,
                             ) -> TransferBoard:
    """Squad and homegrown impact of one signing for a team.

    Homegrown reads as approved players aged at most 21 at the
    season start -- the pathway cohort the quota protects.
    """
    from seasonline.timeutil import age_on
    from seasonline.transfers_planning import registration_impact

    impact_team = repo.get("team", team_id)
    impact_season = repo.get("season", season_id)
    season_start = parse_date(str(impact_season["starts_on"]), field="starts_on")
    from seasonline.sql_shapes import REGISTRATION_PLAYER_JOIN

    squad_rows = repo.store.query(
        "SELECT p.date_of_birth" + REGISTRATION_PLAYER_JOIN
        + " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'",
        (team_id, int(impact_season["id"])))
    homegrown = sum(1 for row in squad_rows
                    if age_on(parse_date(str(row["date_of_birth"])),
                              season_start) <= 21)
    impact = registration_impact(
        len(squad_rows), squad_limit, homegrown, homegrown_minimum,
        incoming_homegrown=incoming_homegrown)
    return {"team_id": team_id, "team": impact_team["name"],
            "season_id": int(impact_season["id"]),
            "size_before": impact.size_before, "size_after": impact.size_after,
            "homegrown_before": impact.homegrown_before,
            "homegrown_after": impact.homegrown_after,
            "slots_free_after": impact.slots_free_after,
            "homegrown_shortfall_after": impact.homegrown_shortfall_after,
            "compliant_before": impact.compliant_before,
            "compliant_after": impact.compliant_after}
