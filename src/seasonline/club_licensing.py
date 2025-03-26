"""Club licensing and compliance audit engines over stored facts.

A licence verdict reads what the store holds: the home venue
and its certification facts, the approved squad against the
division roster floor, open invoice balances, team documents
(licence, insurance, constitution, risk assessment) and a
named club contact.  There is no stored safeguarding-officer
field, so the risk-assessment document is judged by its own
name and never dressed up as an officer.  Pure functions;
adapters read teams, venues, registrations, invoices,
documents and discipline cases into these facts.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _lic_bad

LIC_REQUIRED_DOCUMENTS = ("licence", "insurance", "constitution")
LIC_EVIDENCE_DOCUMENTS = ("licence", "insurance", "constitution",
                          "risk-assessment", "consent-form")
LIC_DOCUMENT_STATUSES = ("valid", "expiring", "expired", "superseded")


class LicDocument(NamedTuple):
    """One stored team document, expiry and evidence flags."""

    lic_doc_type: str
    lic_doc_status: str
    lic_doc_expires_on: date | None = None
    lic_doc_has_reference: bool = False
    lic_doc_has_issued: bool = False


class ClubFact(NamedTuple):
    """One club team and every licensing fact the store holds."""

    lic_team_id: int
    lic_club: str
    lic_division: str
    lic_tier: int
    lic_roster_min: int
    lic_squad: int
    lic_contact: bool
    lic_venue_name: str | None = None
    lic_venue_status: str | None = None
    lic_venue_capacity: int | None = None
    lic_venue_surface: str | None = None
    lic_venue_pitches: int = 1
    lic_venue_floodlights: bool = False
    lic_open_cents: int = 0
    lic_overdue_cents: int = 0
    lic_oldest_overdue_days: int = 0
    lic_documents: tuple[LicDocument, ...] = ()
    lic_open_cases: int = 0
    lic_decided_cases: int = 0
    lic_points_deducted: int = 0
    lic_fines_cents: int = 0
    lic_ineligible_cases: int = 0
    lic_pending_registrations: int = 0


def checked_clubs(facts: Sequence[ClubFact]) -> tuple[ClubFact, ...]:
    """Clubs in name order, refusing malformed licensing facts."""
    _lic_bad(not facts, "lic_clubs_empty", "at least one club is required")
    _lic_bad(any(fact.lic_team_id < 1 for fact in facts), "lic_team_id",
             "licensing team id must be positive")
    _lic_bad(len({fact.lic_team_id for fact in facts}) != len(facts),
             "lic_club_duplicate", "licensing team ids must be unique")
    _lic_bad(any(not fact.lic_club.strip() or not fact.lic_division.strip()
                 for fact in facts), "lic_club_name",
             "licensing club and division must be named")
    _lic_bad(any(not 1 <= fact.lic_tier <= 20 for fact in facts), "lic_tier_range",
             "licensing division tier must lie in 1..20")
    _lic_bad(any(min(fact.lic_roster_min, fact.lic_squad, fact.lic_open_cents,
                     fact.lic_overdue_cents, fact.lic_oldest_overdue_days,
                     fact.lic_open_cases, fact.lic_decided_cases,
                     fact.lic_points_deducted, fact.lic_fines_cents,
                     fact.lic_ineligible_cases, fact.lic_pending_registrations) < 0
                 for fact in facts), "lic_fact_negative",
             "licensing counts and cents must not be negative")
    _lic_bad(any(fact.lic_overdue_cents > fact.lic_open_cents for fact in facts),
             "lic_overdue_exceeds_open", "overdue cents cannot exceed open cents")
    for lic_fact in facts:
        _lic_bad(any(doc.lic_doc_status not in LIC_DOCUMENT_STATUSES
                     for doc in lic_fact.lic_documents), "lic_document_status",
                 f"licensing document status must be one of {LIC_DOCUMENT_STATUSES}")
        _lic_bad(any(not doc.lic_doc_type.strip() for doc in lic_fact.lic_documents),
                 "lic_document_type", "licensing document type must be named")
    return tuple(sorted(facts, key=lambda fact: (fact.lic_club, fact.lic_team_id)))


def document_state(fact: ClubFact, doc_type: str, *, as_of: date) -> str:
    """Valid, expiring, expired or missing for one document type.

    The best live document of the type wins: a valid licence
    beside an expired predecessor is a licensed club with
    history, while a document stored valid past its expiry is
    expired by the calendar, whatever its status says.
    """
    lic_states: list[str] = []
    for lic_doc in fact.lic_documents:
        if lic_doc.lic_doc_type != doc_type or lic_doc.lic_doc_status == "superseded":
            continue  # other document types do not judge this state
        lic_expired = lic_doc.lic_doc_status == "expired" or (
            lic_doc.lic_doc_expires_on is not None and lic_doc.lic_doc_expires_on < as_of)
        lic_expiring = (lic_doc.lic_doc_expires_on is not None
                        and (lic_doc.lic_doc_expires_on - as_of).days <= 30)
        lic_states.append("expired" if lic_expired
                          else "expiring" if lic_expiring else "valid")
    for lic_state in ("valid", "expiring", "expired"):
        if lic_state in lic_states:
            return lic_state
    return "missing"
