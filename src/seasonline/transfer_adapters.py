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
from seasonline.store import Row
from seasonline.timeutil import parse_date
from seasonline.transfer_deadline import (
    season_deadline_queue,
    team_registration_impact,
)
from seasonline.window_planning import (
    TransferWindow,
    deadline_extension,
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

__all__ = ["season_deadline_queue", "team_registration_impact"]


def _transfer_season(repo: Repository,
                     transfer_id: int) -> tuple[Row, Row]:
    """A stored transfer with its season row, fetched together."""
    transfer = repo.get("transfer", transfer_id)
    return transfer, repo.get("season", int(transfer["season_id"]))


def transfer_deadline_extension(repo: Repository, transfer_id: int, *,
                                submitted_on: str,
                                deal_sheet_on: str | None = None,
                                extension_days: int = 2) -> TransferBoard:
    """Deadline-extension verdict for a stored transfer submission.

    The judged window is the season window the submission falls
    in or most recently closed; a deal sheet lodged by that
    window's close earns the extension days to complete.
    """
    extension_transfer, extension_season = _transfer_season(
        repo, transfer_id)
    submitted_day = parse_date(submitted_on, field="submitted_on")
    windows = _season_windows(extension_season)
    judged_window = windows[0]
    for window in windows:
        if submitted_day >= window.window_opens_on:
            judged_window = window
    verdict = deadline_extension(
        judged_window, submitted_on=submitted_day,
        deal_sheet_on=(parse_date(deal_sheet_on, field="deal_sheet_on")
                       if deal_sheet_on else None),
        extension_days=extension_days)
    return {"transfer_id": transfer_id,
            "player_id": extension_transfer["player_id"],
            "season_id": extension_transfer["season_id"],
            "window": judged_window.transfer_window_name,
            "window_closes_on": judged_window.window_closes_on.isoformat(),
            "submitted_on": submitted_on, "deal_sheet_on": deal_sheet_on,
            "extension_days": extension_days,
            "status": verdict.deadline_status,
            "effective_close": verdict.deadline_effective_close.isoformat(),
            "days_late": verdict.deadline_days_late}
