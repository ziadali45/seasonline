"""Club licensing adapters over a seeded season."""

from seasonline.club_licensing_adapters import (
    season_club_licence,
    season_club_renewal,
    season_compliance_horizon,
)
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, make_player, register_for


def _licensed_season(repo: Repository, setup: dict) -> dict:
    """Alpha with venue facts, squad and licence papers stored."""
    club_alpha = setup["teams"][0]
    repo.update("team", int(club_alpha["id"]),
                {"home_venue_id": int(setup["venue"]["id"]), "club_name": "Alpha"},
                actor=ACTOR, at=AT)  # home venue
    repo.update("venue", int(setup["venue"]["id"]),
                {"capacity": 3000, "surface": "grass", "floodlights": True},
                actor=ACTOR, at=AT)  # venue facts
    for club_index in range(3):
        register_for(repo, make_player(repo, f"Alpha Player {club_index}"), club_alpha)
    for club_kind in ("licence", "insurance", "constitution"):
        repo.create("document", {"owner_type": "team", "owner_id": int(club_alpha["id"]),
            "title": f"Alpha {club_kind}", "document_type": club_kind,
            "issued_on": "2026-08-01", "expires_on": "2027-06-01",
            "reference": f"REF-{club_kind}"}, actor=ACTOR, at=AT, status="valid")
    return {"season_id": int(setup["season"]["id"]), "alpha": club_alpha}


def test_licence_renewal_horizon_boards_over_seeded_season(
        repo: Repository, setup: dict) -> None:  # licensing boards
    club = _licensed_season(repo, setup)
    licence_board = season_club_licence(repo, club["season_id"], as_of="2026-09-01",
                                        changing_rooms=4)  # inspected rooms
    licence_lines = licence_board["lines"]
    assert isinstance(licence_lines, list) and licence_board["clubs"] == 2
    licence_alpha = next(row for row in licence_lines if row["club"] == "Alpha")
    assert licence_alpha["documents_valid"] == 3 and licence_alpha["squad"] == 3
    assert licence_alpha["venue_level"] == "B"
    renewal_board = season_club_renewal(repo, club["season_id"], as_of="2026-09-01")
    renewal_lines = renewal_board["lines"]
    assert isinstance(renewal_lines, list)
    renewal_alpha = next(row for row in renewal_lines if row["club"] == "Alpha")
    assert renewal_alpha["verdict"] == "ready"
    assert renewal_alpha["next_expiry_on"] == "2027-06-01"
    horizon_board = season_compliance_horizon(repo, club["season_id"], as_of="2026-09-01",
                                              horizon_days=400)
    horizon_lines = horizon_board["lines"]
    assert isinstance(horizon_lines, list) and horizon_board["deadlines"] == 3
    assert all(row["club"] == "Alpha" for row in horizon_lines)


def test_risk_evidence_audit_boards_over_seeded_season(
        repo: Repository, setup: dict) -> None:  # risk evidence audit
    from seasonline.club_licensing_views import (
        season_club_audit,
        season_club_evidence,
        season_club_risk,
    )

    view_club = _licensed_season(repo, setup)
    risk_board = season_club_risk(repo, view_club["season_id"], as_of="2026-09-01")
    risk_view_lines = risk_board["lines"]
    assert isinstance(risk_view_lines, list) and risk_board["high"] == 0
    assert all(row["score"] == 0 for row in risk_view_lines)
    evidence_board = season_club_evidence(repo, view_club["season_id"], as_of="2026-09-01")
    evidence_lines = evidence_board["lines"]
    assert isinstance(evidence_lines, list)
    evidence_alpha = next(row for row in evidence_lines if row["club"] == "Alpha")
    assert evidence_alpha["present"] == 3 and evidence_alpha["complete_bp"] == 6000
    audit_board = season_club_audit(repo, view_club["season_id"], as_of="2026-09-01",
                                    changing_rooms=4)
    audit_lines = audit_board["lines"]
    assert isinstance(audit_lines, list) and audit_board["clubs"] == 2
    assert audit_board["pass"] + audit_board["conditional"] + audit_board["fail"] == 2


def test_club_risk_reads_overdue_invoices_and_discipline_cases(
        repo: Repository, setup: dict) -> None:  # overdue risk
    from seasonline.club_licensing_views import season_club_risk
    from tests.factories import issued_invoice, make_case, make_player

    risk_club = _licensed_season(repo, setup)
    issued_invoice(repo, setup, 60000, "2026-08-10")
    make_case(repo, make_player(repo, "Risk Player"), setup["teams"][0],
              offence="ineligible-player", reported_on="2026-08-20")
    risk_board = season_club_risk(repo, risk_club["season_id"], as_of="2026-11-30")
    risk_lines = risk_board["lines"]
    assert isinstance(risk_lines, list)
    risk_alpha = next(row for row in risk_lines if row["club"] == "Alpha")
    assert risk_alpha["overdue_cents"] == 60000
    assert risk_alpha["oldest_overdue_days"] == 112
    assert risk_alpha["ineligible_cases"] == 1 and risk_alpha["open_cases"] == 1
    assert risk_alpha["score"] == 10 + 10 + 10 + 10 + 5 + 15
    assert risk_alpha["verdict"] == "high" and risk_board["high"] == 1


def test_club_audit_conditional_when_evidence_partial(
        repo: Repository, setup: dict) -> None:  # partial evidence
    from seasonline.club_licensing_views import season_club_audit

    audit_club = _licensed_season(repo, setup)
    audit_board = season_club_audit(repo, audit_club["season_id"], as_of="2026-09-01",
                                    changing_rooms=4)  # inspected audit rooms
    audit_partial_lines = audit_board["lines"]
    assert isinstance(audit_partial_lines, list)
    audit_alpha = next(row for row in audit_partial_lines if row["club"] == "Alpha")
    assert audit_alpha["evidence_bp"] == 6000
    assert audit_alpha["verdict"] in ("conditional", "fail")
    assert "evidence:risk-assessment:missing" in audit_alpha["blockers"]
    assert "evidence:consent-form:missing" in audit_alpha["blockers"]
