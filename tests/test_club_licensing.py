"""Club licensing engines: criteria, renewal, risk and evidence."""

from datetime import date

from seasonline.club_licensing import ClubFact, LicDocument, checked_clubs, document_state
from tests.factories import refusal_batch

LIC_AS_OF = date(2026, 9, 1)


def lic_document(doc_type: str, *, status: str = "valid",
                 expires_on: date | None = date(2027, 6, 1),
                 reference: bool = True, issued: bool = True) -> LicDocument:
    return LicDocument(lic_doc_type=doc_type, lic_doc_status=status,
        lic_doc_expires_on=expires_on, lic_doc_has_reference=reference,
        lic_doc_has_issued=issued)


def lic_club(team_id: int, club: str, **overrides: object) -> ClubFact:
    lic_base = ClubFact(lic_team_id=team_id, lic_club=club, lic_division="Premier",
        lic_tier=2, lic_roster_min=11, lic_squad=16, lic_contact=True,
        lic_venue_name="Alpha Arena", lic_venue_status="active",
        lic_venue_capacity=3000, lic_venue_surface="grass", lic_venue_pitches=1,
        lic_venue_floodlights=True,
        lic_documents=tuple(lic_document(kind) for kind in
                            ("licence", "insurance", "constitution")))
    return lic_base._replace(**overrides)


def test_checked_clubs_and_document_state_calendar_wins() -> None:
    lic_panel = (lic_club(2, "Beta"), lic_club(1, "Alpha"))
    assert [fact.lic_club for fact in checked_clubs(lic_panel)] == ["Alpha", "Beta"]
    lic_stale = lic_club(3, "Gamma", lic_documents=(
        lic_document("licence", expires_on=date(2026, 8, 1)),
        lic_document("insurance", expires_on=date(2026, 9, 20))))
    assert document_state(lic_stale, "licence", as_of=LIC_AS_OF) == "expired"
    assert document_state(lic_stale, "insurance", as_of=LIC_AS_OF) == "expiring"
    assert document_state(lic_stale, "constitution", as_of=LIC_AS_OF) == "missing"
    with refusal_batch("checked_clubs_and_document_state_calendar_wins") as case:
        case('lic_clubs_empty', lambda: checked_clubs(()))
        case("lic_club_duplicate", lambda: checked_clubs((lic_club(4, "A"), lic_club(4, "B"))))
        case("lic_overdue_exceeds_open", lambda: checked_clubs(
            (lic_club(5, "C", lic_open_cents=100, lic_overdue_cents=200),)))
        case('lic_document_status',
             lambda: checked_clubs(
                 (lic_club(6, 'D', lic_documents=(lic_document('licence', status='pending'),)),),
             ))


def test_licence_checklist_scores_criteria_and_names_blockers() -> None:
    from seasonline.club_licensing import licence_lines

    lic_panel = (lic_club(11, "Alpha"),
        lic_club(12, "Beta", lic_squad=9, lic_overdue_cents=5000, lic_open_cents=5000),
        lic_club(13, "Gamma", lic_venue_name=None, lic_contact=False,
                 lic_documents=(lic_document("licence"),)))
    lic_board = licence_lines(lic_panel, as_of=LIC_AS_OF, changing_rooms=4)
    assert [row.licence_club for row in lic_board] == ["Gamma", "Beta", "Alpha"]
    lic_alpha = lic_board[2]
    assert lic_alpha.licence_verdict == "licensed" and lic_alpha.licence_score_bp == 10000
    assert lic_alpha.licence_venue_level == "B" and lic_alpha.licence_required_level == "B"
    assert lic_alpha.licence_documents_valid == 3 and lic_alpha.licence_blockers == ()
    lic_beta = lic_board[1]
    assert lic_beta.licence_score_bp == 6000 and lic_beta.licence_verdict == "refused"
    assert lic_beta.licence_blockers == ("squad:9/11", "fees_overdue:5000c")
    lic_gamma = lic_board[0]
    assert lic_gamma.licence_score_bp == 4000 + 2500 // 3
    assert lic_gamma.licence_blockers == ("venue:missing", "document_insurance:missing",
                                      "document_constitution:missing", "contact:missing")
    with refusal_batch("licence_checklist_scores_criteria_and_names_blockers") as case:
        case('lic_pass_score', lambda: licence_lines(lic_panel, as_of=LIC_AS_OF, pass_score_bp=0))


def test_renewal_readiness_and_horizon_escalation() -> None:
    from seasonline.club_licensing_boards import horizon_lines, renewal_lines

    renewal_panel = (lic_club(21, "Alpha"),
        lic_club(22, "Beta", lic_documents=(
            lic_document("licence", expires_on=date(2026, 10, 15)),
            lic_document("insurance", expires_on=date(2026, 9, 10)),
            lic_document("constitution", expires_on=None))),
        lic_club(23, "Gamma", lic_documents=(
            lic_document("licence", expires_on=date(2026, 7, 1)),)))
    renewal_board = renewal_lines(renewal_panel, as_of=LIC_AS_OF)
    assert [row.renewal_club for row in renewal_board] == ["Gamma", "Beta", "Alpha"]
    assert renewal_board[0].renewal_verdict == "overdue"
    assert renewal_board[0].renewal_licence_days_left == -62
    renewal_beta = renewal_board[1]
    assert renewal_beta.renewal_verdict == "due_soon"
    assert renewal_beta.renewal_next_expiry_kind == "insurance"
    assert renewal_beta.renewal_next_expiry_on == date(2026, 9, 10)
    assert renewal_beta.renewal_documents_expiring == 1
    assert renewal_beta.renewal_blockers == ("document_constitution:no_expiry",)
    assert renewal_board[2].renewal_verdict == "ready"
    horizon_board = horizon_lines(renewal_panel, as_of=LIC_AS_OF, horizon_days=90)
    assert [(row.horizon_club, row.horizon_document, row.horizon_verdict)
            for row in horizon_board] == [("Gamma", "licence", "overdue"),
                ("Beta", "insurance", "critical"), ("Beta", "licence", "watch")]
    assert horizon_board[0].horizon_escalation == "board"
    assert horizon_board[1].horizon_escalation == "owner"
    with refusal_batch("renewal_readiness_and_horizon_escalation") as case:
        case('lic_renewal_warn',
             lambda: renewal_lines(renewal_panel, as_of=LIC_AS_OF, warn_days=366))
        case('lic_horizon_days',
             lambda: horizon_lines(renewal_panel, as_of=LIC_AS_OF, horizon_days=0))


def test_club_risk_legs_and_evidence_gaps() -> None:
    from seasonline.club_licensing_boards import evidence_lines, risk_lines

    risk_panel = (lic_club(31, "Alpha"),
        lic_club(32, "Beta", lic_open_cents=160000, lic_overdue_cents=160000,
                 lic_oldest_overdue_days=100, lic_open_cases=2,
                 lic_points_deducted=3, lic_ineligible_cases=1,
                 lic_pending_registrations=4,
                 lic_documents=(lic_document("licence"),
                                lic_document("insurance", reference=False))))
    risk_board = risk_lines(risk_panel)
    assert [row.risk_club for row in risk_board] == ["Beta", "Alpha"]
    risk_beta = risk_board[0]
    assert risk_beta.risk_score == 10 + 30 + 10 + 10 + 10 + 6 + 15 + 12
    assert risk_beta.risk_verdict == "high"
    assert "ineligible_cases:1:+15" in risk_beta.risk_reasons
    assert risk_board[1].risk_score == 0 and risk_board[1].risk_verdict == "low"
    evidence_board = evidence_lines(risk_panel, as_of=LIC_AS_OF)
    evidence_beta = evidence_board[0]
    assert evidence_beta.evidence_club == "Beta" and evidence_beta.evidence_present == 1
    assert evidence_beta.evidence_complete_bp == 2000
    assert evidence_beta.evidence_gaps == ("insurance:unreferenced",
        "constitution:missing", "risk-assessment:missing", "consent-form:missing")
    assert evidence_beta.evidence_verdict == "partial"
    with refusal_batch("club_risk_legs_and_evidence_gaps") as case:
        case('lic_risk_scores', lambda: risk_lines(risk_panel, high_score=20, medium_score=20))


def test_club_audit_composes_licence_renewal_risk_evidence() -> None:
    from seasonline.club_audit_summary import audit_lines, audit_summary
    from seasonline.club_licensing import licence_lines
    from seasonline.club_licensing_boards import evidence_lines, renewal_lines, risk_lines

    audit_docs = tuple(lic_document(kind) for kind in
                       ("licence", "insurance", "constitution",
                        "risk-assessment", "consent-form"))
    audit_panel = (lic_club(41, "Alpha", lic_documents=audit_docs),
                   lic_club(42, "Beta", lic_squad=5, lic_documents=()))
    audit_board = audit_lines(
        licence_lines(audit_panel, as_of=LIC_AS_OF, changing_rooms=4),
        renewal_lines(audit_panel, as_of=LIC_AS_OF), risk_lines(audit_panel),
        evidence_lines(audit_panel, as_of=LIC_AS_OF))
    assert [row.audit_club for row in audit_board] == ["Beta", "Alpha"]
    assert audit_board[1].audit_verdict == "pass" and audit_board[1].ok is True
    assert audit_board[0].audit_verdict == "fail"
    assert "evidence:licence:missing" in audit_board[0].blockers
    assert audit_summary(audit_board) == (2, 1, 0, 1)
    with refusal_batch("club_audit_composes_licence_renewal_risk_evidence") as case:
        case('lic_audit_panel_mismatch',
             lambda: audit_lines(licence_lines(audit_panel, as_of=LIC_AS_OF, changing_rooms=4),
             renewal_lines(audit_panel[:1], as_of=LIC_AS_OF), risk_lines(audit_panel),
             evidence_lines(audit_panel, as_of=LIC_AS_OF)))
        case('lic_audit_summary_empty', lambda: audit_summary(()))


def test_licensing_boards_are_order_independent_and_bounded() -> None:
    import random

    from seasonline.club_licensing import licence_lines
    from seasonline.club_licensing_boards import evidence_lines, risk_lines

    lic_rng = random.Random(20261227)
    lic_panel = []
    for lic_index in range(10):
        lic_docs = tuple(lic_document(kind) for kind in
                         ("licence", "insurance", "constitution")
                         if lic_rng.random() < 0.7)
        lic_overdue = lic_rng.choice((0, 0, 25000, 120000))
        lic_panel.append(lic_club(200 + lic_index, f"Prop Club {lic_index:02d}",
            lic_squad=lic_rng.randrange(5, 22), lic_documents=lic_docs,
            lic_open_cents=lic_overdue, lic_overdue_cents=lic_overdue,
            lic_oldest_overdue_days=lic_rng.randrange(0, 140),
            lic_open_cases=lic_rng.randrange(0, 4),
            lic_pending_registrations=lic_rng.randrange(0, 6)))
    lic_shuffled = list(lic_panel)
    lic_rng.shuffle(lic_shuffled)
    assert licence_lines(lic_panel, as_of=LIC_AS_OF, changing_rooms=4) == \
        licence_lines(lic_shuffled, as_of=LIC_AS_OF, changing_rooms=4)
    assert risk_lines(lic_panel) == risk_lines(lic_shuffled)
    assert evidence_lines(lic_panel, as_of=LIC_AS_OF) == \
        evidence_lines(lic_shuffled, as_of=LIC_AS_OF)
    for lic_line in licence_lines(lic_panel, as_of=LIC_AS_OF, changing_rooms=4):
        assert 0 <= lic_line.licence_score_bp <= 10000
        assert (lic_line.licence_verdict == "licensed") == (
            lic_line.licence_score_bp >= 7000 and not lic_line.licence_blockers)
    for lic_risk in risk_lines(lic_panel):
        assert lic_risk.risk_score >= 0
        assert (lic_risk.risk_verdict == "high") == (lic_risk.risk_score >= 50)
