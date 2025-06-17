"""Awards tally, ceremony readiness and honours audit boards.

Ballots are not stored, so the tally takes declared vote counts
per bloc, echoed as ``declared_not_stored``.  Readiness and the
honours audit read stored awards, ceremonies and bracket slots.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.awards_boards import HonoursFact, ReadinessFact, honours_lines, readiness_verdict
from seasonline.awards_voting import TallyFact, tally_lines
from seasonline.board_shapes import board_lines, season_board, verdict_count
from seasonline.errors import InputError, refuse_input_if
from seasonline.playoff_honours import SlotOutcome, allocate_honours
from seasonline.repository import Repository
from seasonline.season_lifecycle import phase_of_status
from seasonline.sql_shapes import BRACKET_DIVISION_JOIN


def parse_declared_votes(votes: str) -> tuple[TallyFact, ...]:
    """Declared ``Name:player,coach,media;...`` vote counts, refused loudly.

    A subject named twice refuses here rather than tallying two
    rows for one nominee, and a bloc count above a million is a
    transcription error, not a ballot: both refuse with the
    format code so the operator fixes the declared string.
    """
    parse_facts: list[TallyFact] = []
    for chunk in votes.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        name, sep, parse_counts = chunk.rpartition(":")
        parts = [part.strip() for part in parse_counts.split(",")]
        refuse_input_if(not sep or not name.strip() or len(parts) != 3
                        or not all(part.isdigit() for part in parts)
                        or any(int(part) > 1000000 for part in parts)
                        or name.strip() in {fact.tally_subject for fact in parse_facts},
                        "vote_tally_format",
                        "votes read Name:player,coach,media;Name:player,coach,media")
        parse_facts.append(TallyFact(tally_subject=name.strip(), tally_player_votes=int(parts[0]),
                               tally_coach_votes=int(parts[1]), tally_media_votes=int(parts[2])))
    refuse_input_if(not parse_facts, "vote_tally_empty", "at least one nominee needs votes")
    return tuple(parse_facts)


def season_award_tally(repo: Repository, season_id: int, *, as_of: str,
                       votes: str, player_weight: int = 3, coach_weight: int = 2,
                       media_weight: int = 1) -> dict[str, object]:
    """Weighted tally at declared ballot counts, ties shared."""
    _awardtally_season, _awardtally_day = repo.season_at(season_id, as_of)
    award_board = tally_lines(parse_declared_votes(votes), player_weight=player_weight,
                        coach_weight=coach_weight, media_weight=media_weight)
    return season_board(season_id, as_of, ballots_basis="declared_not_stored",
        player_weight=player_weight, coach_weight=coach_weight,
        media_weight=media_weight, nominees=len(award_board),
        winners=verdict_count(award_board, "tally_verdict", "winner")
        + verdict_count(award_board, "tally_verdict", "tied_winner"),
        lines=board_lines(award_board, ("subject", "tally_subject"),
            ("player_votes", "tally_player_votes"), ("coach_votes", "tally_coach_votes"),
            ("media_votes", "tally_media_votes"), ("points", "tally_weighted_points"),
            ("share_basis_points", "tally_share_basis_points"),
            ("margin_to_leader", "tally_margin_to_leader"),
            ("player_share_bp", "tally_player_share_bp"),
            ("coach_share_bp", "tally_coach_share_bp"), ("media_share_bp", "tally_media_share_bp"),
            ("rank", "tally_rank"), ("verdict", "tally_verdict")))


def season_awards_readiness(repo: Repository, season_id: int, *, as_of: str) -> dict[str, object]:
    """Ceremony readiness over stored awards and ceremonies."""
    awards_season, _day = repo.season_at(season_id, as_of)
    awards_counts = repo.store.query_one(
        "SELECT SUM(CASE WHEN status = 'nominated' THEN 1 ELSE 0 END) AS nominated,"
        " SUM(CASE WHEN status = 'shortlisted' THEN 1 ELSE 0 END) AS shortlisted,"
        " SUM(CASE WHEN status = 'awarded' THEN 1 ELSE 0 END) AS awarded,"
        " SUM(CASE WHEN status = 'withdrawn' THEN 1 ELSE 0 END) AS withdrawn,"
        " SUM(CASE WHEN status = 'awarded' AND (citation IS NULL OR citation = '')"
        " THEN 1 ELSE 0 END) AS citation_missing,"
        " SUM(CASE WHEN status = 'awarded' AND awarded_on IS NULL THEN 1 ELSE 0 END)"
        " AS date_missing FROM awards WHERE season_id = ?", (season_id,))
    ceremonies = repo.store.query_one(
        "SELECT SUM(CASE WHEN status = 'scheduled' THEN 1 ELSE 0 END) AS scheduled,"
        " SUM(CASE WHEN status = 'held' THEN 1 ELSE 0 END) AS held"
        " FROM honours_ceremonies WHERE season_id = ?", (season_id,))
    brackets = repo.store.query_one("SELECT COUNT(*) AS total,"
        " SUM(CASE WHEN b.status = 'complete' THEN 1 ELSE 0 END) AS complete"
        " FROM playoff_brackets b" + BRACKET_DIVISION_JOIN
        + " WHERE d.season_id = ?", (season_id,))
    if awards_counts is None or ceremonies is None or brackets is None:
        raise InputError("vote_readiness_counts", "award counts are unavailable")
    awards_verdict = readiness_verdict(ReadinessFact(
        ready_phase=phase_of_status(str(awards_season["status"])),
        ready_nominated=int(awards_counts["nominated"] or 0),
        ready_shortlisted=int(awards_counts["shortlisted"] or 0),
        ready_awarded=int(awards_counts["awarded"] or 0),
        ready_withdrawn=int(awards_counts["withdrawn"] or 0),
        ready_citation_missing=int(awards_counts["citation_missing"] or 0),
        ready_date_missing=int(awards_counts["date_missing"] or 0),
        ready_ceremonies_scheduled=int(ceremonies["scheduled"] or 0),
        ready_ceremonies_held=int(ceremonies["held"] or 0),
        ready_brackets_complete=int(brackets["complete"] or 0),
        ready_brackets_total=int(brackets["total"] or 0)))
    return season_board(season_id, as_of, phase=awards_verdict.ready_season_phase,
        awards=awards_verdict.ready_awards_total,
        decided_basis_points=awards_verdict.ready_decided_basis_points,
        ceremony_bp=awards_verdict.ready_ceremony_bp, citation_bp=awards_verdict.ready_citation_bp,
        shortlist_bp=awards_verdict.ready_shortlist_bp,
        blockers=list(awards_verdict.ready_blockers), verdict=awards_verdict.ready_verdict)


def _honours_facts(repo: Repository, season_id: int, as_of: str) -> tuple[HonoursFact, ...]:
    """Expected podium per bracket against stored ceremony and trophy.

    Slots, ceremonies, trophy awards and team names are read
    set-based for the whole season and grouped in memory: the
    first ceremony per bracket and first award per trophy name
    win, exactly as the per-bracket reads ordered them, without
    a query per bracket or placement.
    """
    _honoursfacts_season, _honoursfacts_day = repo.season_at(season_id, as_of)
    brackets = repo.store.query("SELECT b.id, b.name, b.status FROM playoff_brackets b"
        + BRACKET_DIVISION_JOIN + " WHERE d.season_id = ?"
        " ORDER BY b.name, b.id", (season_id,))
    slot_rows = repo.store.query("SELECT s.bracket_id, s.round_name, s.status, s.home_team_id,"
        " s.away_team_id, s.winner_team_id FROM bracket_slots s"
        " JOIN playoff_brackets b ON b.id = s.bracket_id" + BRACKET_DIVISION_JOIN
        + " WHERE d.season_id = ?"
        " ORDER BY s.bracket_id, s.id", (season_id,))
    slots_by_bracket: dict[int, list[SlotOutcome]] = {}
    for slot_row in slot_rows:
        slots_by_bracket.setdefault(int(slot_row["bracket_id"]), []).append(
            SlotOutcome(round_name=str(slot_row["round_name"]), status=str(slot_row["status"]),
                        home_team_id=slot_row["home_team_id"],
                        away_team_id=slot_row["away_team_id"],
                        winner_team_id=slot_row["winner_team_id"]))
    ceremony_rows = repo.store.query("SELECT c.bracket_id, c.status, champ.name AS champion,"
        " runner.name AS runner_up, third.name AS third_place" " FROM honours_ceremonies c"
        " LEFT JOIN teams champ ON champ.id = c.champion_team_id"
        " LEFT JOIN teams runner ON runner.id = c.runner_up_team_id"
        " LEFT JOIN teams third ON third.id = c.third_place_team_id"
        " WHERE c.season_id = ? ORDER BY c.id", (season_id,))
    ceremony_by_bracket: dict[int, dict[int, str | None]] = {}
    ceremony_status: dict[int, str] = {}
    for ceremony_row in ceremony_rows:
        bracket_key = int(ceremony_row["bracket_id"])
        if bracket_key not in ceremony_by_bracket:
            ceremony_by_bracket[bracket_key] = {
                1: ceremony_row["champion"], 2: ceremony_row["runner_up"],
                3: ceremony_row["third_place"]}
            ceremony_status[bracket_key] = str(ceremony_row["status"])
    trophy_status: dict[str, str] = {}
    for award_row in repo.store.query(
            "SELECT name, status FROM awards WHERE season_id = ? ORDER BY id", (season_id,)):
        trophy_status.setdefault(str(award_row["name"]), str(award_row["status"]))
    team_names = {int(team_row["id"]): str(team_row["name"])
                  for team_row in repo.store.query("SELECT id, name FROM teams")}
    honours_facts: list[HonoursFact] = []
    for bracket in brackets:
        bracket_id = int(bracket["id"])
        podium = allocate_honours(str(bracket["name"]), str(bracket["status"]),
                                 tuple(slots_by_bracket.get(bracket_id, ())))
        stored = ceremony_by_bracket.get(bracket_id, {1: None, 2: None, 3: None})
        for placement in podium.placements:
            honours_facts.append(HonoursFact(hon_bracket=str(bracket["name"]),
                hon_place=placement.place, hon_trophy=placement.trophy,
                hon_expected_team=team_names.get(placement.team_id),
                hon_stored_team=stored[placement.place],
                hon_award_status=trophy_status.get(placement.trophy),
                hon_ceremony_status=ceremony_status.get(bracket_id)))
    return tuple(honours_facts)


def season_honours_audit(repo: Repository, season_id: int, *, as_of: str) -> dict[str, object]:
    """Honours roll consistency per decided bracket placement."""
    honours_facts = _honours_facts(repo, season_id, as_of)
    if not honours_facts:
        return season_board(season_id, as_of, placements=0, inconsistent=0, lines=[])
    honours_board = honours_lines(honours_facts)
    return season_board(season_id, as_of, placements=len(honours_board),
        inconsistent=verdict_count(honours_board, "hon_verdict", "inconsistent"),
        lines=board_lines(honours_board, ("bracket", "hon_bracket"), ("place", "hon_place"),
            ("trophy", "hon_trophy"),
            ("expected_team", "hon_expected_team"),
            ("stored_team", "hon_stored_team"),
            ("flags", lambda row: list(row.hon_flags)),
            ("verdict", "hon_verdict")))
