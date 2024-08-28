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
    """Loan cover_caps and goalkeeper cover judged together for a team.

    The cover_emergency exception and the loan cover_caps interact: a club
    at its loan-in cap cannot use even a genuine keeper crisis,
    and a club with keeper cover gains nothing from spare cap.
    This board names both verdicts and the combined answer --
    whether an cover_emergency loan is usable right now, and which
    leg blocks it when it is not.
    """
    cover_emergency = team_emergency_loan(repo, team_id, season_id=season_id,
                                    as_of=as_of)
    cover_entries = _loan_entries(repo, team_id, season_id)
    cover_caps = _loan_board_fields(cover_entries, str(cover_emergency["team"]),
                              max_in=max_in, max_out=max_out,
                              max_same_division_in=max_same_division_in)
    cover_emergency_blockers = cover_emergency["blockers"]
    cover_blockers = [f"emergency:{blocker}" for blocker in
                (cover_emergency_blockers
                 if isinstance(cover_emergency_blockers, list) else [])]
    if cover_caps["verdict"] != "within_limits":
        cover_cap_blockers = cover_caps["blockers"]
        cover_blockers.extend(f"caps:{blocker}" for blocker in
                        (cover_cap_blockers
                         if isinstance(cover_cap_blockers, list) else []))
    return {"team_id": team_id, "team": cover_emergency["team"],
            "season_id": season_id, "as_of": as_of,
            "emergency_eligible": cover_emergency["eligible"],
            "fit_goalkeepers": cover_emergency["fit_goalkeepers"],
            "window_open": cover_emergency["window_open"],
            "loan_verdict": cover_caps["verdict"],
            "loans_in": cover_caps["loans_in"], "loans_out": cover_caps["loans_out"],
            "same_division_in": cover_caps["same_division_in"],
            "usable_now": not cover_blockers,
            "blockers": cover_blockers,
            "squad_size": len(_approved_squad(repo, team_id, season_id)),
            "goalkeepers": cover_emergency["goalkeepers"],
            "loans": cover_caps["loans"]}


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
    keeper_rows = repo.store.query(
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
            for row in keeper_rows
            if team_id is None or int(row["team_id"]) == team_id]


def _emergency_line(keepers: list[dict[str, object]],
                    window_open: bool) -> dict[str, object]:
    """Emergency emergency_verdict fields from one team's keeper rows."""
    unavailable_keepers = sum(1 for keeper in keepers if not keeper["available"])
    emergency_verdict = emergency_loan_verdict(
        registered_goalkeepers=len(keepers),
        unavailable_goalkeepers=unavailable_keepers, window_open=window_open)
    return {"registered_goalkeepers": len(keepers),
            "unavailable_goalkeepers": unavailable_keepers,
            "fit_goalkeepers": emergency_verdict.emergency_fit_goalkeepers,
            "eligible": emergency_verdict.emergency_eligible,
            "blockers": list(emergency_verdict.emergency_blockers)}


def season_goalkeeper_cover(repo: Repository, season_id: int, *,
                            as_of: str) -> TransferBoard:
    """Goalkeeper cover for every team in a cover_season at ``as_of``.

    One batched keeper query for the whole cover_season; each team
    line carries the emergency verdict its own cover earns, so
    a league office sees every crisis club on one board rather
    than polling teams one by one.  Teams with no registered
    keeper are named, not omitted.  A cover_season with no teams
    refuses rather than reporting an empty board as covered.
    """
    cover_season = repo.get("season", season_id)
    cover_day = parse_date(as_of, field="as_of")
    cover_lines, cover_window = _cover_lines(repo, cover_season, season_id, cover_day)
    return {"season_id": season_id, "as_of": as_of,
            "window_open": cover_window is not None,
            "open_window": (cover_window.transfer_window_name
                            if cover_window else None),
            "teams": len(cover_lines),
            "eligible_teams": [line["team"] for line in cover_lines
                               if line["eligible"]],
            "crisis_teams": [line["team"] for line in cover_lines
                             if int(str(line["fit_goalkeepers"])) < 2],
            "cover": cover_lines}


def _cover_lines(repo: Repository, season: Row, season_id: int,
                 reading_day: date
                 ) -> tuple[list[dict[str, object]],
                            TransferWindow | None]:
    """Per-team keeper cover cover_rows for a season, thinnest first."""
    cover_team_rows = repo.store.query(
        "SELECT t.id, t.name, d.name AS division FROM teams t"
        " JOIN divisions d ON d.id = t.division_id"
        " WHERE d.season_id = ? ORDER BY d.name, t.name", (season_id,))
    if not cover_team_rows:
        raise RefusalError("goalkeeper_cover_no_teams",
                           f"season {season_id} has no teams to judge")
    cover_keepers = _goalkeeper_rows(repo, None, season_id, reading_day)
    keepers_by_team: dict[int, list[dict[str, object]]] = {}
    for keeper in cover_keepers:
        keepers_by_team.setdefault(int(str(keeper["team_id"])), []).append(keeper)
    cover_window = _open_window(season, reading_day)
    cover_rows = []
    for cover_team_row in cover_team_rows:
        own_keepers = keepers_by_team.get(int(cover_team_row["id"]), [])
        cover_rows.append({
            "team_id": int(cover_team_row["id"]), "team": cover_team_row["name"],
            "division": cover_team_row["division"],
            **_emergency_line(own_keepers, cover_window is not None),
            "goalkeepers": [{key: value for key, value in keeper.items()
                             if key != "team_id"} for keeper in own_keepers]})
    cover_rows.sort(key=lambda line: (line["fit_goalkeepers"], line["team"]))
    return cover_rows, cover_window


def team_emergency_candidates(repo: Repository, team_id: int, *,
                              season_id: int, as_of: str,
                              min_surplus: int = 1) -> TransferBoard:
    """Surplus fit_candidates goalkeepers elsewhere in the candidate_season.

    A candidate club holds more fit_candidates candidate_keepers than the two a
    squad needs, by at least ``min_surplus``; its fit_candidates candidate_keepers
    are named so a crisis club can ask, while the lending
    club's own cover after lending one is stated beside them.
    The asking club itself never appears, and a club that is
    not in crisis still gets the board -- keeper_surplus is a fact
    about the candidate_season, not only about the asker.
    """
    if not 1 <= min_surplus <= 5:
        raise InputError("emergency_min_surplus",
                         "minimum keeper_surplus must lie in 1..5")
    candidate_emergency = team_emergency_loan(repo, team_id, season_id=season_id,
                                    as_of=as_of)
    candidate_season = repo.get("season", season_id)
    candidate_day = parse_date(as_of, field="as_of")
    candidate_lines, _window = _cover_lines(repo, candidate_season, season_id, candidate_day)
    candidate_clubs = []
    for candidate_line in candidate_lines:
        if candidate_line["team_id"] == team_id:
            continue
        keeper_surplus = int(str(candidate_line["fit_goalkeepers"])) - 2
        if keeper_surplus < min_surplus:
            continue
        candidate_keepers = candidate_line["goalkeepers"]
        fit_candidates = [keeper for keeper in
               (candidate_keepers if isinstance(candidate_keepers, list) else [])
               if keeper["available"]]
        candidate_clubs.append({
            "team_id": candidate_line["team_id"], "team": candidate_line["team"],
            "division": candidate_line["division"],
            "fit_goalkeepers": candidate_line["fit_goalkeepers"],
            "surplus": keeper_surplus,
            "cover_after_lending": int(str(candidate_line["fit_goalkeepers"])) - 1,
            "candidates": fit_candidates})
    candidate_clubs.sort(key=lambda row: (-int(str(row["surplus"])),
                                     str(row["team"])))
    return {"team_id": team_id, "team": candidate_emergency["team"],
            "season_id": season_id, "as_of": as_of,
            "emergency_eligible": candidate_emergency["eligible"],
            "fit_goalkeepers": candidate_emergency["fit_goalkeepers"],
            "min_surplus": min_surplus,
            "candidate_clubs": len(candidate_clubs),
            "candidates": candidate_clubs}


def team_emergency_loan(repo: Repository, team_id: int, *,
                        season_id: int, as_of: str) -> TransferBoard:
    """Emergency goalkeeper-loan verdict for a emergency_team at ``as_of``.

    Registered goalkeepers are the approved registrations whose
    player position names a keeper; unavailable ones are not
    active or suspended that day.  The exception only bites
    outside a transfer emergency_window with fewer than two fit emergency_keepers,
    so an open emergency_window blocks it however thin the cover is.
    A emergency_team outside the named emergency_season refuses rather than
    judging another emergency_season's squad by accident.
    """
    emergency_team = repo.get("team", team_id)
    emergency_season = repo.get("season", season_id)
    emergency_day = parse_date(as_of, field="as_of")
    emergency_team_season = repo.store.scalar_int(
        "SELECT d.season_id FROM teams t"
        " JOIN divisions d ON d.id = t.division_id WHERE t.id = ?",
        (team_id,))
    if emergency_team_season != season_id:
        raise RefusalError(
            "emergency_team_season",
            f"team {team_id} does not play in season {season_id}")
    emergency_keepers = [{key: value for key, value in keeper.items()
                if key != "team_id"}
               for keeper in _goalkeeper_rows(repo, team_id, season_id,
                                              emergency_day)]
    emergency_window = _open_window(emergency_season, emergency_day)
    return {"team_id": team_id, "team": emergency_team["name"],
            "season_id": season_id, "as_of": as_of,
            "window_open": emergency_window is not None,
            "open_window": (emergency_window.transfer_window_name
                            if emergency_window else None),
            **_emergency_line(emergency_keepers, emergency_window is not None),
            "goalkeepers": emergency_keepers}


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
    """Recall-clause verdict for a stored loan recall_transfer at ``as_of``.

    Only approved or completed loans can be recalled; a permanent
    recall_transfer or a dead loan refuses by code.  Appearances count
    distinct fixtures with a recorded event for the borrowing
    team up to the reading date.  Recall clause_windows are the clause
    terms the operator declares, or the recall_season clause_windows when no
    clause window is declared -- the recall_basis is named in output.
    """
    recall_transfer, recall_season = _transfer_season(repo, transfer_id)
    recall_day = parse_date(as_of, field="as_of")
    if recall_transfer["reason"] != "loan":
        raise RefusalError("recall_not_loan",
                           f"transfer {transfer_id} is not a loan")
    if recall_transfer["status"] not in ("approved", "completed"):
        raise RefusalError(
            "recall_loan_inactive",
            f"loan recall_transfer {transfer_id} is {recall_transfer['status']}")
    clause_windows, recall_basis = _recall_windows(recall_season, recall_opens_on,
                                     recall_closes_on)
    recall_appearances = _loan_appearances(
        repo, int(recall_transfer["player_id"]), int(recall_transfer["to_team_id"]),
        recall_day)
    recall_player = repo.get("player", int(recall_transfer["player_id"]))
    parent_club = repo.get("team", int(recall_transfer["from_team_id"]))
    borrowing_club = repo.get("team", int(recall_transfer["to_team_id"]))
    return {"transfer_id": transfer_id, "player_id": recall_transfer["player_id"],
            "player": recall_player["full_name"],
            "parent_team": parent_club["name"], "borrowing_team": borrowing_club["name"],
            "season_id": recall_transfer["season_id"], "as_of": as_of,
            "window_basis": recall_basis,
            "windows": _window_lines(clause_windows),
            **_recall_line(recall_appearances, clause_windows, recall_day,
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
    """Every live loan in a queue_season judged for recall at ``as_of``.

    Appearances batch in one grouped query however many loans
    the queue_season holds; queue_windows are the queue_season queue_windows, named as
    the queue_basis.  Active recalls sort first, then queue_counts
    short, then outside-window loans, so the queue reads in
    the order a parent club would act on it.  A queue_season with
    no live loans reports an empty queue, not a refusal --
    no loans is a true answer here.
    """
    queue_season = repo.get("season", season_id)
    queue_day = parse_date(as_of, field="as_of")
    queue_loans = repo.store.query(
        "SELECT tr.id, tr.player_id, tr.from_team_id, tr.to_team_id,"
        " p.full_name AS player, ft.name AS parent_team,"
        " tt.name AS borrowing_team FROM transfers tr"
        " JOIN players p ON p.id = tr.player_id"
        " JOIN teams ft ON ft.id = tr.from_team_id"
        " JOIN teams tt ON tt.id = tr.to_team_id"
        " WHERE tr.season_id = ? AND tr.reason = 'loan'"
        " AND tr.status IN ('approved', 'completed') ORDER BY tr.id",
        (season_id,))
    queue_appearance_rows = repo.store.query(
        "SELECT e.player_id, e.team_id,"
        " COUNT(DISTINCT e.fixture_id) AS appearances"
        " FROM match_events e JOIN fixtures f ON f.id = e.fixture_id"
        " WHERE e.status != 'void' AND f.scheduled_on <= ?"
        " GROUP BY e.player_id, e.team_id",
        (queue_day.isoformat(),))
    queue_counts = {(int(queue_row["player_id"]), int(queue_row["team_id"])):
                   int(queue_row["appearances"]) for queue_row in queue_appearance_rows}
    queue_windows, queue_basis = _recall_windows(queue_season, None, None)
    queue_lines = []
    for queue_row in queue_loans:
        queue_count = queue_counts.get(
            (int(queue_row["player_id"]), int(queue_row["to_team_id"])), 0)
        queue_lines.append({
            "transfer_id": int(queue_row["id"]),
            "player_id": int(queue_row["player_id"]), "player": queue_row["player"],
            "parent_team": queue_row["parent_team"],
            "borrowing_team": queue_row["borrowing_team"],
            **_recall_line(queue_count, queue_windows, queue_day, min_appearances)})
    queue_rank = {"active": 0, "appearances_short": 1, "outside_window": 2}
    queue_lines.sort(key=lambda line: (queue_rank[str(line["status"])],
                                 line["transfer_id"]))
    return {"season_id": season_id, "as_of": as_of,
            "window_basis": queue_basis, "windows": _window_lines(queue_windows),
            "loans": len(queue_lines),
            "active_recalls": [line["player"] for line in queue_lines
                               if line["active"]],
            "queue": queue_lines}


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
    """What a recall does to the borrowing club's borrower_squad.

    The recall impact_verdict rides beside the borrower's approved
    borrower_squad: its size now and squad_after the recall_loanee leaves, the
    recall_loanee's loanee_position position_group, and -- when the recall_loanee is a
    goalkeeper -- the keeper cover that would remain.  A
    recall that drops the borrower below its borrower_division roster
    minimum is named as such, never buried in the counts.
    """
    impact_verdict = transfer_recall_check(repo, transfer_id, as_of=as_of,
                                    min_appearances=min_appearances)
    impact_transfer, _season = _transfer_season(repo, transfer_id)
    borrower_id = int(impact_transfer["to_team_id"])
    season_id = int(impact_transfer["season_id"])
    borrower_squad = _approved_squad(repo, borrower_id, season_id)
    recall_loanee = repo.get("player", int(impact_transfer["player_id"]))
    loanee_position = str(recall_loanee["position"] or "unknown")
    position_group = [row for row in borrower_squad
             if str(row["position"] or "unknown") == loanee_position]
    borrower_division = repo.store.query_one(
        "SELECT d.roster_min, d.name AS division FROM teams t"
        " JOIN divisions d ON d.id = t.division_id WHERE t.id = ?",
        (borrower_id,))
    borrower_roster_min = int(borrower_division["roster_min"]) if borrower_division else 0
    squad_after = len(borrower_squad) - 1
    impact: dict[str, object] = {
        "squad_size": len(borrower_squad), "squad_after_recall": squad_after,
        "roster_minimum": borrower_roster_min,
        "below_roster_minimum": squad_after < borrower_roster_min,
        "loanee_position": loanee_position,
        "position_group": len(position_group),
        "position_group_after": len(position_group) - 1,
        "division": borrower_division["division"] if borrower_division else None}
    if loanee_position.lower() in GOALKEEPER_POSITIONS:
        impact_day = parse_date(as_of, field="as_of")
        borrower_keepers = _goalkeeper_rows(repo, borrower_id, season_id,
                                   impact_day)
        borrower_fit = sum(1 for keeper in borrower_keepers if keeper["available"])
        loanee_is_fit = any(
            keeper["player_id"] == int(impact_transfer["player_id"])
            and keeper["available"] for keeper in borrower_keepers)
        impact["fit_goalkeepers"] = borrower_fit
        impact["fit_goalkeepers_after"] = borrower_fit - (1 if loanee_is_fit else 0)
    return {**impact_verdict, **impact}
