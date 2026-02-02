"""Live awards boards over stored nominations and ceremonies.

Appearances and starts derive from stored team sheets, goals
and cards from match events, cases and suspensions from their
rows.  Ballots and minutes are not stored: turnout, tally and
modelled minutes take declared parameters echoed in the board.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.awards_voting import NomineeFact, shortlist_lines, turnout_verdict
from seasonline.board_shapes import board_lines, season_board, verdict_count
from seasonline.matchday_sheets import parse_player_ids
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_DIVISION_JOIN, SEASON_WHERE


def _nominee_facts(repo: Repository, season_id: int,
                   as_of: str) -> tuple[NomineeFact, ...]:
    """Stored award nominations with sheet and discipline evidence."""
    _nomineefacts_season, _nomineefacts_day = repo.season_at(season_id, as_of)
    award_rows = repo.store.query(
        "SELECT a.id, a.name, a.category, a.status, a.player_id, a.team_id,"
        " p.full_name AS player, t.name AS team,"
        " (SELECT COUNT(*) FROM discipline_cases c WHERE c.player_id = a.player_id"
        " AND c.reported_on <= ?) AS cases,"
        " (SELECT COUNT(*) FROM suspensions s WHERE s.player_id = a.player_id"
        " AND s.starts_on <= ?) AS suspensions,"
        " (SELECT COUNT(*) FROM match_events e JOIN fixtures f ON f.id = e.fixture_id"
        + FIXTURE_DIVISION_JOIN + " WHERE d.season_id = ?"
        " AND e.player_id = a.player_id AND e.status != 'void'"
        " AND e.event_type IN ('goal','penalty')) AS goals,"
        " (SELECT COUNT(*) FROM match_events e JOIN fixtures f ON f.id = e.fixture_id"
        + FIXTURE_DIVISION_JOIN + " WHERE d.season_id = ?"
        " AND e.player_id = a.player_id AND e.status != 'void'"
        " AND e.event_type IN ('yellow-card','red-card')) AS cards"
        " FROM awards a LEFT JOIN players p ON p.id = a.player_id"
        " LEFT JOIN teams t ON t.id = a.team_id"
        " WHERE a.season_id = ? ORDER BY a.name, a.id",
        (as_of, as_of, season_id, season_id, season_id))
    sheet_rows = repo.store.query("SELECT ts.starters, ts.substitutes FROM team_sheets ts"
        " JOIN fixtures f ON f.id = ts.fixture_id" + FIXTURE_DIVISION_JOIN
        + SEASON_WHERE + " AND f.scheduled_on <= ?"
        " AND ts.status != 'withdrawn'", (season_id, as_of))
    starts: dict[int, int] = {}
    nominee_appearances: dict[int, int] = {}
    for sheet in sheet_rows:
        starter_ids = parse_player_ids(str(sheet["starters"]), field="starters")
        bench_ids = parse_player_ids(sheet["substitutes"], field="substitutes")
        for player_id in starter_ids:
            starts[player_id] = starts.get(player_id, 0) + 1
        for player_id in (*starter_ids, *bench_ids):
            nominee_appearances[player_id] = nominee_appearances.get(player_id, 0) + 1
    return tuple(NomineeFact(nom_award_id=int(row["id"]), nom_award=str(row["name"]),
        nom_category=str(row["category"]),
        nom_subject=str(row["player"] or row["team"] or "unattributed"),
        nom_status=str(row["status"]),
        nom_appearances=nominee_appearances.get(int(row["player_id"] or 0), 0),
        nom_starts=starts.get(int(row["player_id"] or 0), 0),
        nom_goals=int(row["goals"] or 0), nom_cards=int(row["cards"] or 0),
        nom_cases=int(row["cases"] or 0),
        nom_suspensions=int(row["suspensions"] or 0)) for row in award_rows)


def season_award_shortlist(repo: Repository, season_id: int, *, as_of: str,
                           min_appearances: int = 5, minutes_per_start: int = 90,
                           min_minutes: int = 0,
                           max_cases: int = 0) -> dict[str, object]:
    """Award shortlist eligibility per stored nomination."""
    award_facts = _nominee_facts(repo, season_id, as_of)
    if not award_facts:
        return season_board(season_id, as_of, min_appearances=min_appearances,
            minutes_per_start=minutes_per_start, min_minutes=min_minutes,
            max_cases=max_cases, minutes_basis="modelled_from_starts",
            nominees=0, eligible=0, lines=[])
    award_board = shortlist_lines(award_facts, min_appearances=min_appearances,
                            minutes_per_start=minutes_per_start,
                            min_minutes=min_minutes, max_cases=max_cases)
    return season_board(season_id, as_of, min_appearances=min_appearances,
        minutes_per_start=minutes_per_start, min_minutes=min_minutes,
        max_cases=max_cases, minutes_basis="modelled_from_starts", nominees=len(award_board),
        eligible=verdict_count(award_board, "nom_verdict", "eligible"),
        lines=board_lines(award_board, ("award_id", "nom_award_id"),
            ("award", "nom_award"), ("category", "nom_category"),
            ("subject", "nom_subject"), ("status", "nom_status"),
            ("appearances", "nom_appearances"),
            ("modelled_minutes", "nom_modelled_minutes"), ("goals", "nom_goals"),
            ("cards", "nom_cards"), ("cases", "nom_cases"),
            ("blockers", lambda row: list(row.nom_blockers)),
            ("verdict", "nom_verdict")))


def season_award_turnout(repo: Repository, season_id: int, *, as_of: str,
                         opens_on: str, closes_on: str, eligible_voters: int,
                         ballots_cast: int,
                         quorum_bp: int = 5000) -> dict[str, object]:
    """Voting window and turnout at declared ballot parameters."""
    _awardturnout_season, _awardturnout_day = repo.season_at(season_id, as_of)
    award_verdict = turnout_verdict(opens_on=opens_on, closes_on=closes_on, as_of=as_of,
                              eligible_voters=eligible_voters,
                              ballots_cast=ballots_cast, quorum_bp=quorum_bp)
    shortlisted = repo.store.scalar_int(
        "SELECT COUNT(*) FROM awards WHERE season_id = ? AND status = 'shortlisted'", (season_id,))
    return season_board(season_id, as_of, ballots_basis="declared_not_stored",
        opens_on=award_verdict.vote_opens_on, closes_on=award_verdict.vote_closes_on,
        window_days=award_verdict.vote_window_days,
        days_remaining=award_verdict.vote_days_remaining,
        eligible_voters=award_verdict.vote_eligible_voters,
        ballots_cast=award_verdict.vote_ballots_cast, quorum_bp=quorum_bp,
        turnout_basis_points=award_verdict.vote_turnout_basis_points,
        state=award_verdict.vote_state, verdict=award_verdict.vote_verdict,
        shortlisted_nominees=shortlisted)
