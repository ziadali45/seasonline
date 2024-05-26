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
