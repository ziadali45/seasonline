"""Club licensing engines: criteria, renewal, risk and evidence."""

from datetime import date

from seasonline.club_licensing import ClubFact, LicDocument, checked_clubs, document_state
from tests.factories import assert_refusals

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
    assert_refusals((("lic_clubs_empty", lambda: checked_clubs(())),
        ("lic_club_duplicate", lambda: checked_clubs((lic_club(4, "A"), lic_club(4, "B")))),
        ("lic_overdue_exceeds_open", lambda: checked_clubs(
            (lic_club(5, "C", lic_open_cents=100, lic_overdue_cents=200),))),
        ("lic_document_status", lambda: checked_clubs((lic_club(6, "D", lic_documents=(
            lic_document("licence", status="pending"),)),)))))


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
    assert_refusals((("lic_pass_score", lambda: licence_lines(lic_panel,
        as_of=LIC_AS_OF, pass_score_bp=0)),))
