"""Live adapters binding transfer engines to stored rows.

Windows derive from the season itself: the registration window
is the summer window, and the winter window runs through January
of the season's closing year.  Nothing here writes; every board
is a verdict an operator reads before acting on a deal.
"""

from __future__ import annotations

from datetime import date

from seasonline.domain_eligibility import registration_window_dates
from seasonline.errors import InputError, RefusalError
from seasonline.loan_rules import (
    LoanEntry,
    emergency_loan_verdict,
    loan_limit_board,
    recall_activation,
)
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


def _loan_entries(repo: Repository, team_id: int,
                  season_id: int) -> list[LoanEntry]:
    """Active loan entries touching a team, direction from its side.

    A transfer whose reason is ``loan`` is a loan move; approved
    and completed loans count, same-division when both teams
    share a division.  One query however many loans touch the
    team, shared by every loan board that reads stored moves.
    """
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
        " ORDER BY tr.id", (season_id, team_id, team_id))
    return [LoanEntry(
        loan_player=str(row["full_name"]),
        loan_direction="in" if int(row["to_team_id"]) == team_id else "out",
        loan_counterpart=str(row["from_name"]
                             if int(row["to_team_id"]) == team_id
                             else row["to_name"]),
        loan_same_division=row["from_division"] == row["to_division"])
        for row in loan_rows]


def _open_window(season: dict[str, object],
                 reading_day: date) -> TransferWindow | None:
    """The season window open at ``reading_day``, or None between."""
    for window in _season_windows(season):
        if window.window_opens_on <= reading_day <= window.window_closes_on:
            return window
    return None


def team_loan_board(repo: Repository, team_id: int, *, season_id: int,
                    as_of: str, max_in: int = 4, max_out: int = 8,
                    max_same_division_in: int = 2) -> TransferBoard:
    """Loan caps for a team, from transfers recorded as loans."""
    loan_team = repo.get("team", team_id)
    parse_date(as_of, field="as_of")  # reading date validated
    entries = _loan_entries(repo, team_id, season_id)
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


GOALKEEPER_POSITIONS = ("goalkeeper", "gk", "keeper")


def _keeper_line(row: Row) -> dict[str, object]:
    """One goalkeeper row with availability and its reason named."""
    reason = (f"player_{row['status']}" if row["status"] != "active"
              else "suspended" if row["suspended"] else None)
    return {"player_id": int(row["id"]), "player": row["full_name"],
            "position": row["position"], "available": reason is None,
            "unavailable_reason": reason}


def _goalkeeper_rows(repo: Repository, team_id: int | None, season_id: int,
                     reading_day: date) -> list[dict[str, object]]:
    """Approved goalkeepers with availability judged at a date.

    A goalkeeper is unavailable when the player row is not
    active or an active suspension covers the reading date;
    the reason is named per keeper so a crisis claim can be
    checked name by name, never taken as a bare count.  A
    ``None`` team reads every team in the season in the same
    one query, each row carrying its team id.
    """
    rows = repo.store.query(
        "SELECT p.id, p.full_name, p.position, p.status, r.team_id,"
        " EXISTS (SELECT 1 FROM suspensions s WHERE s.player_id = p.id"
        "   AND s.status = 'active' AND s.starts_on <= ?"
        "   AND (s.ends_on IS NULL OR s.ends_on >= ?)) AS suspended"
        " FROM registrations r JOIN players p ON p.id = r.player_id"
        " WHERE r.season_id = ? AND r.status = 'approved'"
        " AND lower(coalesce(p.position, '')) IN (?, ?, ?)"
        " ORDER BY r.team_id, p.full_name",
        (reading_day.isoformat(), reading_day.isoformat(),
         season_id, *GOALKEEPER_POSITIONS))
    return [{"team_id": int(row["team_id"]), **_keeper_line(row)}
            for row in rows
            if team_id is None or int(row["team_id"]) == team_id]


def _emergency_line(keepers: list[dict[str, object]],
                    window_open: bool) -> dict[str, object]:
    """Emergency verdict fields from one team's keeper rows."""
    unavailable = sum(1 for keeper in keepers if not keeper["available"])
    verdict = emergency_loan_verdict(
        registered_goalkeepers=len(keepers),
        unavailable_goalkeepers=unavailable, window_open=window_open)
    return {"registered_goalkeepers": len(keepers),
            "unavailable_goalkeepers": unavailable,
            "fit_goalkeepers": verdict.emergency_fit_goalkeepers,
            "eligible": verdict.emergency_eligible,
            "blockers": list(verdict.emergency_blockers)}


def season_goalkeeper_cover(repo: Repository, season_id: int, *,
                            as_of: str) -> TransferBoard:
    """Goalkeeper cover for every team in a season at ``as_of``.

    One batched keeper query for the whole season; each team
    line carries the emergency verdict its own cover earns, so
    a league office sees every crisis club on one board rather
    than polling teams one by one.  Teams with no registered
    keeper are named, not omitted.  A season with no teams
    refuses rather than reporting an empty board as covered.
    """
    season = repo.get("season", season_id)
    reading_day = parse_date(as_of, field="as_of")
    team_rows = repo.store.query(
        "SELECT t.id, t.name, d.name AS division FROM teams t"
        " JOIN divisions d ON d.id = t.division_id"
        " WHERE d.season_id = ? ORDER BY d.name, t.name", (season_id,))
    if not team_rows:
        raise RefusalError("goalkeeper_cover_no_teams",
                           f"season {season_id} has no teams to judge")
    keepers = _goalkeeper_rows(repo, None, season_id, reading_day)
    by_team: dict[int, list[dict[str, object]]] = {}
    for keeper in keepers:
        by_team.setdefault(int(str(keeper["team_id"])), []).append(keeper)
    window = _open_window(season, reading_day)
    lines = []
    for team_row in team_rows:
        own = by_team.get(int(team_row["id"]), [])
        lines.append({
            "team_id": int(team_row["id"]), "team": team_row["name"],
            "division": team_row["division"],
            **_emergency_line(own, window is not None),
            "goalkeepers": [{key: value for key, value in keeper.items()
                             if key != "team_id"} for keeper in own]})
    lines.sort(key=lambda line: (line["fit_goalkeepers"], line["team"]))
    return {"season_id": season_id, "as_of": as_of,
            "window_open": window is not None,
            "open_window": (window.transfer_window_name
                            if window else None),
            "teams": len(lines),
            "eligible_teams": [line["team"] for line in lines
                               if line["eligible"]],
            "crisis_teams": [line["team"] for line in lines
                             if line["fit_goalkeepers"] < 2],
            "cover": lines}


def team_emergency_loan(repo: Repository, team_id: int, *,
                        season_id: int, as_of: str) -> TransferBoard:
    """Emergency goalkeeper-loan verdict for a team at ``as_of``.

    Registered goalkeepers are the approved registrations whose
    player position names a keeper; unavailable ones are not
    active or suspended that day.  The exception only bites
    outside a transfer window with fewer than two fit keepers,
    so an open window blocks it however thin the cover is.
    A team outside the named season refuses rather than
    judging another season's squad by accident.
    """
    team = repo.get("team", team_id)
    season = repo.get("season", season_id)
    reading_day = parse_date(as_of, field="as_of")
    team_season = repo.store.scalar_int(
        "SELECT d.season_id FROM teams t"
        " JOIN divisions d ON d.id = t.division_id WHERE t.id = ?",
        (team_id,))
    if team_season != season_id:
        raise RefusalError(
            "emergency_team_season",
            f"team {team_id} does not play in season {season_id}")
    keepers = [{key: value for key, value in keeper.items()
                if key != "team_id"}
               for keeper in _goalkeeper_rows(repo, team_id, season_id,
                                              reading_day)]
    window = _open_window(season, reading_day)
    return {"team_id": team_id, "team": team["name"],
            "season_id": season_id, "as_of": as_of,
            "window_open": window is not None,
            "open_window": (window.transfer_window_name
                            if window else None),
            **_emergency_line(keepers, window is not None),
            "goalkeepers": keepers}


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


def _loan_appearances(repo: Repository, player_id: int, team_id: int,
                      reading_day: date) -> int:
    """Distinct fixtures with a recorded event for the loanee.

    Events are the stored appearance evidence: a fixture counts
    once however many events the player logged in it, void
    events never count, and fixtures after the reading date
    cannot have been appeared in yet.
    """
    return repo.store.scalar_int(
        "SELECT COUNT(DISTINCT e.fixture_id) FROM match_events e"
        " JOIN fixtures f ON f.id = e.fixture_id"
        " WHERE e.player_id = ? AND e.team_id = ?"
        " AND e.status != 'void' AND f.scheduled_on <= ?",
        (player_id, team_id, reading_day.isoformat()))


def transfer_recall_check(repo: Repository, transfer_id: int, *,
                          as_of: str, min_appearances: int = 0,
                          recall_opens_on: str | None = None,
                          recall_closes_on: str | None = None
                          ) -> TransferBoard:
    """Recall-clause verdict for a stored loan transfer at ``as_of``.

    Only approved or completed loans can be recalled; a permanent
    transfer or a dead loan refuses by code.  Appearances count
    distinct fixtures with a recorded event for the borrowing
    team up to the reading date.  Recall windows are the clause
    terms the operator declares, or the season windows when no
    clause window is declared -- the basis is named in output.
    """
    transfer, season = _transfer_season(repo, transfer_id)
    reading_day = parse_date(as_of, field="as_of")
    if transfer["reason"] != "loan":
        raise RefusalError("recall_not_loan",
                           f"transfer {transfer_id} is not a loan")
    if transfer["status"] not in ("approved", "completed"):
        raise RefusalError(
            "recall_loan_inactive",
            f"loan transfer {transfer_id} is {transfer['status']}")
    if (recall_opens_on is None) != (recall_closes_on is None):
        raise InputError("recall_window_pair",
                         "declare both recall window dates or neither")
    if recall_opens_on is not None and recall_closes_on is not None:
        windows = [(parse_date(recall_opens_on, field="recall_opens_on"),
                    parse_date(recall_closes_on, field="recall_closes_on"))]
        basis = "declared_clause"
    else:
        windows = [(window.window_opens_on, window.window_closes_on)
                   for window in _season_windows(season)]
        basis = "season_windows"
    appearances = _loan_appearances(
        repo, int(transfer["player_id"]), int(transfer["to_team_id"]),
        reading_day)
    verdict = recall_activation(windows, as_of=reading_day,
                                appearances=appearances,
                                min_appearances=min_appearances)
    player = repo.get("player", int(transfer["player_id"]))
    parent = repo.get("team", int(transfer["from_team_id"]))
    borrower = repo.get("team", int(transfer["to_team_id"]))
    return {"transfer_id": transfer_id, "player_id": transfer["player_id"],
            "player": player["full_name"],
            "parent_team": parent["name"], "borrowing_team": borrower["name"],
            "season_id": transfer["season_id"], "as_of": as_of,
            "window_basis": basis,
            "windows": [{"opens_on": opens.isoformat(),
                         "closes_on": closes.isoformat()}
                        for opens, closes in windows],
            "appearances": appearances,
            "min_appearances": min_appearances,
            "status": verdict.recall_status,
            "active": verdict.recall_status == "active",
            "window_closes_on": (verdict.recall_window_closes_on.isoformat()
                                 if verdict.recall_window_closes_on
                                 else None),
            "days_left": verdict.recall_days_left}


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
