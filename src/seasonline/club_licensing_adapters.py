"""Live club licensing boards over a season's clubs.

Batched queries however many clubs: teams with division and
home venue, approved and pending registrations, open invoice
balances, team documents and discipline cases.  Overdue is
judged at ``as_of`` from due date and balance, never from a
stored status the calendar may have overtaken.  A season
with no teams refuses rather than licensing nobody.  Nothing
here writes.
"""

from __future__ import annotations

from seasonline.club_licensing import ClubFact, LicDocument, licence_lines
from seasonline.club_licensing_boards import horizon_lines, renewal_lines
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import TEAM_DIVISION_JOIN, open_invoice_clause
from seasonline.timeutil import parse_date


def club_facts(repo: Repository, season_id: int, *,
               as_of: str) -> tuple[ClubFact, ...]:
    """Licensing facts per club team in the season at ``as_of``."""
    club_season = repo.get("season", season_id)
    club_until = parse_date(as_of, field="as_of")
    club_teams = repo.store.query(
        "SELECT t.id, t.name, t.club_name, t.contact_name, t.contact_email,"
        " d.name AS division, d.tier, d.roster_min, v.name AS venue_name,"
        " v.status AS venue_status, v.capacity AS venue_capacity,"
        " v.surface AS venue_surface, v.pitches AS venue_pitches,"
        " v.floodlights AS venue_floodlights FROM teams t"
        + TEAM_DIVISION_JOIN + " LEFT JOIN venues v ON v.id = t.home_venue_id"
        " WHERE d.season_id = ? AND t.status != 'archived' ORDER BY t.name, t.id",
        (int(club_season["id"]),))
    if not club_teams:
        raise RefusalError("licensing_no_clubs",
                           f"season {season_id} has no clubs to license")
    club_squads = {int(squad_row["team_id"]): (int(squad_row["approved"]),
                                               int(squad_row["pending"]))
                   for squad_row in repo.store.query(
                       "SELECT team_id, SUM(status = 'approved') AS approved,"
                       " SUM(status = 'pending') AS pending FROM registrations"
                       " WHERE season_id = ? GROUP BY team_id", (season_id,))}
    club_invoices = {int(invoice_row["team_id"]): invoice_row
                     for invoice_row in repo.store.query(
        "SELECT team_id, COALESCE(SUM(balance_cents), 0) AS open_cents,"
        " COALESCE(SUM(CASE WHEN due_on < ? THEN balance_cents ELSE 0 END), 0)"
        " AS overdue_cents,"
        " COALESCE(MAX(CASE WHEN due_on < ? AND balance_cents > 0"
        "  THEN julianday(?) - julianday(due_on) ELSE 0 END), 0) AS oldest_days"
        " FROM invoices WHERE season_id = ? AND team_id IS NOT NULL AND "
        + open_invoice_clause() + " GROUP BY team_id",
        (club_until.isoformat(), club_until.isoformat(), club_until.isoformat(),
         season_id))}
    club_documents: dict[int, list[LicDocument]] = {}
    for club_doc in repo.store.query(
            "SELECT owner_id, document_type, status, expires_on, reference, issued_on"
            " FROM documents WHERE owner_type = 'team' ORDER BY owner_id, id", ()):
        club_documents.setdefault(int(club_doc["owner_id"]), []).append(LicDocument(
            lic_doc_type=str(club_doc["document_type"]),
            lic_doc_status=str(club_doc["status"]),
            lic_doc_expires_on=(parse_date(
                str(club_doc["expires_on"]), field="expires_on")  # document expiry
                                if club_doc["expires_on"] else None),
            lic_doc_has_reference=bool(club_doc["reference"]),
            lic_doc_has_issued=bool(club_doc["issued_on"])))
    club_cases = {int(case_row["team_id"]): case_row for case_row in repo.store.query(
        "SELECT team_id,"
        " SUM(status IN ('reported','charged','hearing','appealed')) AS open_cases,"
        " SUM(status = 'decided') AS decided_cases,"
        " COALESCE(SUM(points_deducted), 0) AS points_deducted,"
        " COALESCE(SUM(fine_cents), 0) AS fines_cents,"
        " SUM(offence = 'ineligible-player') AS ineligible_cases"
        " FROM discipline_cases WHERE team_id IS NOT NULL AND reported_on <= ?"
        " GROUP BY team_id", (club_until.isoformat(),))}
    club_found: list[ClubFact] = []
    for club_row in club_teams:
        club_team_id = int(club_row["id"])
        club_approved, club_pending = club_squads.get(club_team_id, (0, 0))
        club_invoice = club_invoices.get(club_team_id)
        club_case = club_cases.get(club_team_id)
        club_found.append(ClubFact(lic_team_id=club_team_id,
            lic_club=str(club_row["club_name"] or club_row["name"]),
            lic_division=str(club_row["division"]), lic_tier=int(club_row["tier"]),
            lic_roster_min=int(club_row["roster_min"]), lic_squad=club_approved,
            lic_contact=bool(club_row["contact_name"] or club_row["contact_email"]),
            lic_venue_name=str(club_row["venue_name"]) if club_row["venue_name"] else None,
            lic_venue_status=(str(club_row["venue_status"])
                              if club_row["venue_status"] else None),
            lic_venue_capacity=(int(club_row["venue_capacity"])
                                if club_row["venue_capacity"] is not None else None),
            lic_venue_surface=(str(club_row["venue_surface"])
                               if club_row["venue_surface"] else None),
            lic_venue_pitches=int(club_row["venue_pitches"] or 1),
            lic_venue_floodlights=bool(club_row["venue_floodlights"]),
            lic_open_cents=int(club_invoice["open_cents"]) if club_invoice else 0,
            lic_overdue_cents=int(club_invoice["overdue_cents"]) if club_invoice else 0,
            lic_oldest_overdue_days=(int(club_invoice["oldest_days"])
                                     if club_invoice else 0),
            lic_documents=tuple(club_documents.get(club_team_id, ())),
            lic_open_cases=int(club_case["open_cases"] or 0) if club_case else 0,
            lic_decided_cases=int(club_case["decided_cases"] or 0) if club_case else 0,
            lic_points_deducted=int(club_case["points_deducted"]) if club_case else 0,
            lic_fines_cents=int(club_case["fines_cents"]) if club_case else 0,
            lic_ineligible_cases=(int(club_case["ineligible_cases"] or 0)
                                  if club_case else 0),
            lic_pending_registrations=club_pending))
    return tuple(club_found)


def season_club_licence(repo: Repository, season_id: int, *, as_of: str,
                        pass_score_bp: int = 7000,  # licence pass
                        changing_rooms: int = 2) -> dict[str, object]:
    """Licence criteria checklist per club at ``as_of``."""
    licence_facts = club_facts(repo, season_id, as_of=as_of)
    licence_board = licence_lines(licence_facts,
                                  as_of=parse_date(as_of, field="as_of"),
                                  pass_score_bp=pass_score_bp,
                                  changing_rooms=changing_rooms)
    return {"season_id": season_id, "as_of": as_of, "clubs": len(licence_board),
            "licensed": sum(1 for row in licence_board
                            if row.licence_verdict == "licensed"),
            "lines": [{"team_id": row.licence_team_id, "club": row.licence_club,
                       "division": row.licence_division, "tier": row.licence_tier,
                       "score_bp": row.licence_score_bp,
                       "venue_level": row.licence_venue_level,
                       "required_level": row.licence_required_level,
                       "squad": row.licence_squad, "roster_min": row.licence_roster_min,
                       "overdue_cents": row.licence_overdue_cents,
                       "documents_valid": row.licence_documents_valid,
                       "verdict": row.licence_verdict,
                       "blockers": list(row.licence_blockers)} for row in licence_board]}


def season_club_renewal(repo: Repository, season_id: int, *, as_of: str,
                        warn_days: int = 60) -> dict[str, object]:
    """Licence renewal readiness per club at ``as_of``."""
    renewal_facts = club_facts(repo, season_id, as_of=as_of)
    renewal_board = renewal_lines(renewal_facts, as_of=parse_date(as_of, field="as_of"),
                                  warn_days=warn_days)
    return {"season_id": season_id, "as_of": as_of, "clubs": len(renewal_board),
            "overdue": sum(1 for row in renewal_board if row.renewal_verdict == "overdue"),
            "lines": [{"team_id": row.renewal_team_id, "club": row.renewal_club,
                       "licence_state": row.renewal_licence_state,
                       "licence_days_left": row.renewal_licence_days_left,
                       "next_expiry_on": (row.renewal_next_expiry_on.isoformat()
                                          if row.renewal_next_expiry_on else None),
                       "next_expiry_kind": row.renewal_next_expiry_kind,
                       "documents_expiring": row.renewal_documents_expiring,
                       "verdict": row.renewal_verdict,
                       "blockers": list(row.renewal_blockers)} for row in renewal_board]}


def season_compliance_horizon(repo: Repository, season_id: int, *, as_of: str,
                              horizon_days: int = 90) -> dict[str, object]:
    """Compliance deadlines with overdue escalation at ``as_of``."""
    horizon_facts = club_facts(repo, season_id, as_of=as_of)
    horizon_board = horizon_lines(horizon_facts, as_of=parse_date(as_of, field="as_of"),
                                  horizon_days=horizon_days)  # horizon board
    return {"season_id": season_id, "as_of": as_of, "horizon_days": horizon_days,
            "deadlines": len(horizon_board),
            "overdue": sum(1 for row in horizon_board if row.horizon_verdict == "overdue"),
            "lines": [{"club": row.horizon_club, "document": row.horizon_document,
                       "expires_on": row.horizon_expires_on.isoformat(),
                       "days_left": row.horizon_days_left,
                       "escalation": row.horizon_escalation,
                       "verdict": row.horizon_verdict} for row in horizon_board]}
