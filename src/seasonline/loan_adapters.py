"""Loan boards: caps, emergency cover and recall verdicts.

Split from ``transfer_adapters`` at the loan seam: window,
free-agent and clause-pricing boards stay there, while every
board judging a loan -- caps against stored loan transfers,
the emergency goalkeeper exception, recall clauses and the
season queues over both -- lives here.  Nothing here writes;
each board is a verdict an operator reads before acting.
"""

from __future__ import annotations

from datetime import date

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
from seasonline.transfer_adapters import (
    TransferBoard,
    _season_windows,
    _transfer_season,
)
from seasonline.window_planning import TransferWindow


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


def _loan_board_fields(entries: list[LoanEntry], club: str, *,
                       max_in: int, max_out: int,
                       max_same_division_in: int) -> dict[str, object]:
    """Loan-cap verdict fields from judged entries."""
    board = loan_limit_board(entries, club=club, max_in=max_in,
                             max_out=max_out,
                             max_same_division_in=max_same_division_in)
    return {"loans_in": board.loan_in_count,
            "loans_out": board.loan_out_count,
            "same_division_in": board.loan_same_division_in,
            "verdict": board.loan_verdict,
            "blockers": list(board.loan_blockers),
            "loans": [{"player": entry.loan_player,
                       "direction": entry.loan_direction,
                       "counterpart": entry.loan_counterpart,
                       "same_division": entry.loan_same_division}
                      for entry in entries]}


def team_loan_board(repo: Repository, team_id: int, *, season_id: int,
                    as_of: str, max_in: int = 4, max_out: int = 8,
                    max_same_division_in: int = 2) -> TransferBoard:
    """Loan caps for a team, from transfers recorded as loans."""
    loan_team = repo.get("team", team_id)
    parse_date(as_of, field="as_of")  # reading date validated
    entries = _loan_entries(repo, team_id, season_id)
    return {"team_id": team_id, "team": loan_team["name"],
            "season_id": int(season_id), "as_of": as_of,
            **_loan_board_fields(entries, str(loan_team["name"]),
                                 max_in=max_in, max_out=max_out,
                                 max_same_division_in=max_same_division_in)}


def team_loan_cover(repo: Repository, team_id: int, *, season_id: int,
                    as_of: str, max_in: int = 4, max_out: int = 8,
                    max_same_division_in: int = 2) -> TransferBoard:
    """Loan caps and goalkeeper cover judged together for a team.

    The emergency exception and the loan caps interact: a club
    at its loan-in cap cannot use even a genuine keeper crisis,
    and a club with keeper cover gains nothing from spare cap.
    This board names both verdicts and the combined answer --
    whether an emergency loan is usable right now, and which
    leg blocks it when it is not.
    """
    emergency = team_emergency_loan(repo, team_id, season_id=season_id,
                                    as_of=as_of)
    entries = _loan_entries(repo, team_id, season_id)
    caps = _loan_board_fields(entries, str(emergency["team"]),
                              max_in=max_in, max_out=max_out,
                              max_same_division_in=max_same_division_in)
    emergency_blockers = emergency["blockers"]
    blockers = [f"emergency:{blocker}" for blocker in
                (emergency_blockers
                 if isinstance(emergency_blockers, list) else [])]
    if caps["verdict"] != "within_limits":
        cap_blockers = caps["blockers"]
        blockers.extend(f"caps:{blocker}" for blocker in
                        (cap_blockers
                         if isinstance(cap_blockers, list) else []))
    return {"team_id": team_id, "team": emergency["team"],
            "season_id": season_id, "as_of": as_of,
            "emergency_eligible": emergency["eligible"],
            "fit_goalkeepers": emergency["fit_goalkeepers"],
            "window_open": emergency["window_open"],
            "loan_verdict": caps["verdict"],
            "loans_in": caps["loans_in"], "loans_out": caps["loans_out"],
            "same_division_in": caps["same_division_in"],
            "usable_now": not blockers,
            "blockers": blockers,
            "squad_size": len(_approved_squad(repo, team_id, season_id)),
            "goalkeepers": emergency["goalkeepers"],
            "loans": caps["loans"]}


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
    lines, window = _cover_lines(repo, season, season_id, reading_day)
    return {"season_id": season_id, "as_of": as_of,
            "window_open": window is not None,
            "open_window": (window.transfer_window_name
                            if window else None),
            "teams": len(lines),
            "eligible_teams": [line["team"] for line in lines
                               if line["eligible"]],
            "crisis_teams": [line["team"] for line in lines
                             if int(str(line["fit_goalkeepers"])) < 2],
            "cover": lines}


def _cover_lines(repo: Repository, season: Row, season_id: int,
                 reading_day: date
                 ) -> tuple[list[dict[str, object]],
                            TransferWindow | None]:
    """Per-team keeper cover lines for a season, thinnest first."""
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
    return lines, window


def team_emergency_candidates(repo: Repository, team_id: int, *,
                              season_id: int, as_of: str,
                              min_surplus: int = 1) -> TransferBoard:
    """Surplus fit goalkeepers elsewhere in the season.

    A candidate club holds more fit keepers than the two a
    squad needs, by at least ``min_surplus``; its fit keepers
    are named so a crisis club can ask, while the lending
    club's own cover after lending one is stated beside them.
    The asking club itself never appears, and a club that is
    not in crisis still gets the board -- surplus is a fact
    about the season, not only about the asker.
    """
    if not 1 <= min_surplus <= 5:
        raise InputError("emergency_min_surplus",
                         "minimum surplus must lie in 1..5")
    emergency = team_emergency_loan(repo, team_id, season_id=season_id,
                                    as_of=as_of)
    season = repo.get("season", season_id)
    reading_day = parse_date(as_of, field="as_of")
    lines, _window = _cover_lines(repo, season, season_id, reading_day)
    candidates = []
    for line in lines:
        if line["team_id"] == team_id:
            continue
        surplus = int(str(line["fit_goalkeepers"])) - 2
        if surplus < min_surplus:
            continue
        keepers = line["goalkeepers"]
        fit = [keeper for keeper in
               (keepers if isinstance(keepers, list) else [])
               if keeper["available"]]
        candidates.append({
            "team_id": line["team_id"], "team": line["team"],
            "division": line["division"],
            "fit_goalkeepers": line["fit_goalkeepers"],
            "surplus": surplus,
            "cover_after_lending": int(str(line["fit_goalkeepers"])) - 1,
            "candidates": fit})
    candidates.sort(key=lambda row: (-int(str(row["surplus"])),
                                     str(row["team"])))
    return {"team_id": team_id, "team": emergency["team"],
            "season_id": season_id, "as_of": as_of,
            "emergency_eligible": emergency["eligible"],
            "fit_goalkeepers": emergency["fit_goalkeepers"],
            "min_surplus": min_surplus,
            "candidate_clubs": len(candidates),
            "candidates": candidates}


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
    windows, basis = _recall_windows(season, recall_opens_on,
                                     recall_closes_on)
    appearances = _loan_appearances(
        repo, int(transfer["player_id"]), int(transfer["to_team_id"]),
        reading_day)
    player = repo.get("player", int(transfer["player_id"]))
    parent = repo.get("team", int(transfer["from_team_id"]))
    borrower = repo.get("team", int(transfer["to_team_id"]))
    return {"transfer_id": transfer_id, "player_id": transfer["player_id"],
            "player": player["full_name"],
            "parent_team": parent["name"], "borrowing_team": borrower["name"],
            "season_id": transfer["season_id"], "as_of": as_of,
            "window_basis": basis,
            "windows": _window_lines(windows),
            **_recall_line(appearances, windows, reading_day,
                           min_appearances)}


def _recall_windows(season: Row, recall_opens_on: str | None,
                    recall_closes_on: str | None
                    ) -> tuple[list[tuple[date, date]], str]:
    """Declared clause windows, or the season windows as fallback."""
    if (recall_opens_on is None) != (recall_closes_on is None):
        raise InputError("recall_window_pair",
                         "declare both recall window dates or neither")
    if recall_opens_on is not None and recall_closes_on is not None:
        return ([(parse_date(recall_opens_on, field="recall_opens_on"),
                  parse_date(recall_closes_on, field="recall_closes_on"))],
                "declared_clause")
    return ([(window.window_opens_on, window.window_closes_on)
             for window in _season_windows(season)], "season_windows")


def _window_lines(windows: list[tuple[date, date]]
                  ) -> list[dict[str, object]]:
    """Window dates as output rows, in declared order."""
    return [{"opens_on": opens.isoformat(),
             "closes_on": closes.isoformat()}
            for opens, closes in windows]


def _recall_line(appearances: int, windows: list[tuple[date, date]],
                 reading_day: date,
                 min_appearances: int) -> dict[str, object]:
    """Recall verdict fields from appearances and windows."""
    verdict = recall_activation(windows, as_of=reading_day,
                                appearances=appearances,
                                min_appearances=min_appearances)
    return {"appearances": appearances,
            "min_appearances": min_appearances,
            "status": verdict.recall_status,
            "active": verdict.recall_status == "active",
            "window_closes_on": (verdict.recall_window_closes_on.isoformat()
                                 if verdict.recall_window_closes_on
                                 else None),
            "days_left": verdict.recall_days_left}


def season_recall_queue(repo: Repository, season_id: int, *,
                        as_of: str,
                        min_appearances: int = 0) -> TransferBoard:
    """Every live loan in a season judged for recall at ``as_of``.

    Appearances batch in one grouped query however many loans
    the season holds; windows are the season windows, named as
    the basis.  Active recalls sort first, then appearances
    short, then outside-window loans, so the queue reads in
    the order a parent club would act on it.  A season with
    no live loans reports an empty queue, not a refusal --
    no loans is a true answer here.
    """
    season = repo.get("season", season_id)
    reading_day = parse_date(as_of, field="as_of")
    loan_rows = repo.store.query(
        "SELECT tr.id, tr.player_id, tr.from_team_id, tr.to_team_id,"
        " p.full_name AS player, ft.name AS parent_team,"
        " tt.name AS borrowing_team FROM transfers tr"
        " JOIN players p ON p.id = tr.player_id"
        " JOIN teams ft ON ft.id = tr.from_team_id"
        " JOIN teams tt ON tt.id = tr.to_team_id"
        " WHERE tr.season_id = ? AND tr.reason = 'loan'"
        " AND tr.status IN ('approved', 'completed') ORDER BY tr.id",
        (season_id,))
    appearance_rows = repo.store.query(
        "SELECT e.player_id, e.team_id,"
        " COUNT(DISTINCT e.fixture_id) AS appearances"
        " FROM match_events e JOIN fixtures f ON f.id = e.fixture_id"
        " WHERE e.status != 'void' AND f.scheduled_on <= ?"
        " GROUP BY e.player_id, e.team_id",
        (reading_day.isoformat(),))
    appearances = {(int(row["player_id"]), int(row["team_id"])):
                   int(row["appearances"]) for row in appearance_rows}
    windows, basis = _recall_windows(season, None, None)
    lines = []
    for row in loan_rows:
        count = appearances.get(
            (int(row["player_id"]), int(row["to_team_id"])), 0)
        lines.append({
            "transfer_id": int(row["id"]),
            "player_id": int(row["player_id"]), "player": row["player"],
            "parent_team": row["parent_team"],
            "borrowing_team": row["borrowing_team"],
            **_recall_line(count, windows, reading_day, min_appearances)})
    rank = {"active": 0, "appearances_short": 1, "outside_window": 2}
    lines.sort(key=lambda line: (rank[str(line["status"])],
                                 line["transfer_id"]))
    return {"season_id": season_id, "as_of": as_of,
            "window_basis": basis, "windows": _window_lines(windows),
            "loans": len(lines),
            "active_recalls": [line["player"] for line in lines
                               if line["active"]],
            "queue": lines}


def _approved_squad(repo: Repository, team_id: int,
                    season_id: int) -> list[Row]:
    """Approved registrations for a team-season with positions."""
    return repo.store.query(
        "SELECT p.id, p.full_name, p.position FROM registrations r"
        " JOIN players p ON p.id = r.player_id"
        " WHERE r.team_id = ? AND r.season_id = ?"
        " AND r.status = 'approved' ORDER BY p.full_name",
        (team_id, season_id))


def transfer_recall_impact(repo: Repository, transfer_id: int, *,
                           as_of: str,
                           min_appearances: int = 0) -> TransferBoard:
    """What a recall does to the borrowing club's squad.

    The recall verdict rides beside the borrower's approved
    squad: its size now and after the loanee leaves, the
    loanee's position group, and -- when the loanee is a
    goalkeeper -- the keeper cover that would remain.  A
    recall that drops the borrower below its division roster
    minimum is named as such, never buried in the counts.
    """
    verdict = transfer_recall_check(repo, transfer_id, as_of=as_of,
                                    min_appearances=min_appearances)
    transfer, _season = _transfer_season(repo, transfer_id)
    borrower_id = int(transfer["to_team_id"])
    season_id = int(transfer["season_id"])
    squad = _approved_squad(repo, borrower_id, season_id)
    loanee = repo.get("player", int(transfer["player_id"]))
    position = str(loanee["position"] or "unknown")
    group = [row for row in squad
             if str(row["position"] or "unknown") == position]
    division = repo.store.query_one(
        "SELECT d.roster_min, d.name AS division FROM teams t"
        " JOIN divisions d ON d.id = t.division_id WHERE t.id = ?",
        (borrower_id,))
    roster_min = int(division["roster_min"]) if division else 0
    after = len(squad) - 1
    impact: dict[str, object] = {
        "squad_size": len(squad), "squad_after_recall": after,
        "roster_minimum": roster_min,
        "below_roster_minimum": after < roster_min,
        "loanee_position": position,
        "position_group": len(group),
        "position_group_after": len(group) - 1,
        "division": division["division"] if division else None}
    if position.lower() in GOALKEEPER_POSITIONS:
        reading_day = parse_date(as_of, field="as_of")
        keepers = _goalkeeper_rows(repo, borrower_id, season_id,
                                   reading_day)
        fit = sum(1 for keeper in keepers if keeper["available"])
        loanee_fit = any(
            keeper["player_id"] == int(transfer["player_id"])
            and keeper["available"] for keeper in keepers)
        impact["fit_goalkeepers"] = fit
        impact["fit_goalkeepers_after"] = fit - (1 if loanee_fit else 0)
    return {**verdict, **impact}
