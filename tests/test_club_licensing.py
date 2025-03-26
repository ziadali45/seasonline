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
