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
from seasonline.venue_certification import VenueFacts, certify_venue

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


class LicenceLine(NamedTuple):
    """Licence criteria checklist verdict for one club."""

    licence_team_id: int
    licence_club: str
    licence_division: str
    licence_tier: int
    licence_score_bp: int
    licence_venue_level: str | None
    licence_required_level: str
    licence_squad: int
    licence_roster_min: int
    licence_overdue_cents: int
    licence_documents_valid: int
    licence_verdict: str
    licence_blockers: tuple[str, ...]


def _required_venue_level(tier: int) -> str:
    """Certification level a division tier must be hosted at."""
    return "A" if tier <= 1 else "B" if tier == 2 else "C" if tier <= 4 \
        else "D" if tier <= 6 else "E"


def licence_lines(facts: Sequence[ClubFact], *, as_of: date,
                  pass_score_bp: int = 7000,
                  changing_rooms: int = 2) -> tuple[LicenceLine, ...]:
    """Weighted licence checklist: venue, squad, fees, papers, contact.

    Weights are venue 2500bp, squad 2000bp, fees 2000bp,
    required documents 2500bp shared across licence,
    insurance and constitution, and contact 1000bp.  Venue
    certification reads stored capacity, surface and pitches
    with floodlights at the standing 200-lux assumption and
    caller-supplied changing rooms, as the venue certification
    board takes them; a venue missing capacity or surface
    scores nothing for the
    criterion and names the missing fact.  Fees pass only
    with no overdue balance.  ``licensed`` needs the pass
    score and no blocker; a passing score with blockers is
    ``conditional``; below it, ``refused``.
    """
    _lic_bad(not 1 <= pass_score_bp <= 10_000, "lic_pass_score",
             "licence pass score must lie in 1..10000bp")
    _lic_bad(not 0 <= changing_rooms <= 40, "lic_changing_rooms",
             "licence changing rooms must lie in 0..40")
    licence_found: list[LicenceLine] = []
    for lic_fact in checked_clubs(facts):
        licence_blockers: list[str] = []
        licence_score = 0
        licence_required_level = _required_venue_level(lic_fact.lic_tier)
        licence_venue_level: str | None = None
        if lic_fact.lic_venue_name is None:
            licence_blockers.append("venue:missing")
        elif lic_fact.lic_venue_status != "active":
            licence_blockers.append(f"venue:not_active:{lic_fact.lic_venue_status}")
        elif lic_fact.lic_venue_capacity is None or not lic_fact.lic_venue_surface:
            licence_blockers.append("venue:facts_missing")
        if (lic_fact.lic_venue_name is not None and lic_fact.lic_venue_status == "active"
                and lic_fact.lic_venue_capacity is not None and lic_fact.lic_venue_surface):
            licence_venue_level = certify_venue(VenueFacts(
                facts_capacity=lic_fact.lic_venue_capacity,
                facts_floodlight_lux=200 if lic_fact.lic_venue_floodlights else 0,
                facts_surface=lic_fact.lic_venue_surface.strip().lower(),
                facts_pitches=lic_fact.lic_venue_pitches,
                facts_changing_rooms=changing_rooms)).certified_level
            if licence_venue_level <= licence_required_level:
                licence_score += 2500
            if licence_venue_level > licence_required_level:
                licence_blockers.append(
                    f"venue:level_{licence_venue_level}_below_{licence_required_level}")
        licence_score += 2000 if lic_fact.lic_squad >= lic_fact.lic_roster_min else 0
        if lic_fact.lic_squad < lic_fact.lic_roster_min:
            licence_blockers.append(f"squad:{lic_fact.lic_squad}/{lic_fact.lic_roster_min}")
        licence_score += 2000 if lic_fact.lic_overdue_cents == 0 else 0
        if lic_fact.lic_overdue_cents:
            licence_blockers.append(f"fees_overdue:{lic_fact.lic_overdue_cents}c")
        licence_valid_docs = 0
        for lic_kind in LIC_REQUIRED_DOCUMENTS:
            lic_state = document_state(lic_fact, lic_kind, as_of=as_of)
            if lic_state in ("valid", "expiring"):
                licence_valid_docs += 1
            if lic_state not in ("valid", "expiring"):
                licence_blockers.append(f"document_{lic_kind}:{lic_state}")
        licence_score += 2500 * licence_valid_docs // len(LIC_REQUIRED_DOCUMENTS)
        licence_score += 1000 if lic_fact.lic_contact else 0
        if not lic_fact.lic_contact:
            licence_blockers.append("contact:missing")
        licence_verdict = ("licensed" if licence_score >= pass_score_bp and not licence_blockers
                       else "conditional" if licence_score >= pass_score_bp else "refused")
        licence_found.append(LicenceLine(licence_team_id=lic_fact.lic_team_id,
            licence_club=lic_fact.lic_club, licence_division=lic_fact.lic_division,
            licence_tier=lic_fact.lic_tier, licence_score_bp=licence_score,
            licence_venue_level=licence_venue_level, licence_required_level=licence_required_level,
            licence_squad=lic_fact.lic_squad, licence_roster_min=lic_fact.lic_roster_min,
            licence_overdue_cents=lic_fact.lic_overdue_cents,
            licence_documents_valid=licence_valid_docs, licence_verdict=licence_verdict,
            licence_blockers=tuple(licence_blockers)))
    licence_rank = {"refused": 0, "conditional": 1, "licensed": 2}
    return tuple(sorted(licence_found, key=lambda row: (licence_rank[row.licence_verdict],
                                                    row.licence_score_bp, row.licence_club)))


class RenewalLine(NamedTuple):
    """Licence renewal readiness for one club."""

    renewal_team_id: int
    renewal_club: str
    renewal_licence_state: str
    renewal_licence_days_left: int | None
    renewal_next_expiry_on: date | None
    renewal_next_expiry_kind: str | None
    renewal_documents_expiring: int
    renewal_verdict: str  # overdue, due_soon or ready
    renewal_blockers: tuple[str, ...]


def _live_documents(fact: ClubFact) -> tuple[LicDocument, ...]:
    """Non-superseded documents, the ones renewal judges."""
    return tuple(doc for doc in fact.lic_documents
                 if doc.lic_doc_status != "superseded")


def renewal_lines(facts: Sequence[ClubFact], *, as_of: date,
                  warn_days: int = 60) -> tuple[RenewalLine, ...]:
    """Which clubs must renew what, and by when.

    The licence document drives the verdict -- missing or
    expired is ``overdue``, inside ``warn_days`` is
    ``due_soon``, beyond it ``ready`` -- while the next expiry
    across every required document names the earliest renewal
    the club actually faces, which is often insurance rather
    than the licence itself.  A required document with no
    expiry date is named, never read as perpetual cover.
    """
    _lic_bad(not 0 <= warn_days <= 365, "lic_renewal_warn",
             "renewal warning window must lie in 0..365 days")
    renewal_found: list[RenewalLine] = []
    for renewal_fact in checked_clubs(facts):
        renewal_state = document_state(renewal_fact, "licence", as_of=as_of)
        renewal_licence_days = min(
            ((doc.lic_doc_expires_on - as_of).days for doc in _live_documents(renewal_fact)
             if doc.lic_doc_type == "licence" and doc.lic_doc_expires_on is not None),
            default=None)  # no dated licence document
        renewal_dated = [(doc.lic_doc_expires_on, doc.lic_doc_type)
                         for doc in _live_documents(renewal_fact)
                         if doc.lic_doc_type in LIC_REQUIRED_DOCUMENTS
                         and doc.lic_doc_expires_on is not None]
        renewal_next = min(renewal_dated, default=(None, None))
        renewal_blockers = tuple(blocker for blocker in (
            f"licence:{renewal_state}" if renewal_state in ("missing", "expired") else "",
            *(f"document_{kind}:no_expiry" for kind in LIC_REQUIRED_DOCUMENTS
              if document_state(renewal_fact, kind, as_of=as_of) != "missing"
              and not any(doc.lic_doc_type == kind and doc.lic_doc_expires_on is not None
                          for doc in _live_documents(renewal_fact)))) if blocker)
        renewal_verdict = ("overdue" if renewal_state in ("missing", "expired")
                           else "due_soon" if renewal_licence_days is not None
                           and renewal_licence_days <= warn_days else "ready")
        renewal_found.append(RenewalLine(renewal_team_id=renewal_fact.lic_team_id,
            renewal_club=renewal_fact.lic_club, renewal_licence_state=renewal_state,
            renewal_licence_days_left=renewal_licence_days,
            renewal_next_expiry_on=renewal_next[0], renewal_next_expiry_kind=renewal_next[1],
            renewal_documents_expiring=sum(
                1 for kind in LIC_REQUIRED_DOCUMENTS
                if document_state(renewal_fact, kind, as_of=as_of) == "expiring"),
            renewal_verdict=renewal_verdict, renewal_blockers=renewal_blockers))
    renewal_rank = {"overdue": 0, "due_soon": 1, "ready": 2}
    return tuple(sorted(renewal_found, key=lambda row: (renewal_rank[row.renewal_verdict],
        row.renewal_licence_days_left if row.renewal_licence_days_left is not None
        else 10**9, row.renewal_club)))


class HorizonLine(NamedTuple):
    """One compliance deadline inside the horizon, escalated."""

    horizon_club: str
    horizon_document: str
    horizon_expires_on: date
    horizon_days_left: int
    horizon_escalation: str
    horizon_verdict: str


def horizon_lines(facts: Sequence[ClubFact], *, as_of: date,
                  horizon_days: int = 90) -> tuple[HorizonLine, ...]:
    """Every required-document deadline in the horizon, worst first.

    Overdue documents escalate by age -- manager to seven
    days, compliance lead to thirty, board beyond -- the same
    ladder the document renewal plan uses; deadlines inside
    thirty days are ``critical``, inside the horizon
    ``watch``.  Documents beyond the horizon stay off the
    board, and a club with none due simply has no lines.
    """
    _lic_bad(not 1 <= horizon_days <= 730, "lic_horizon_days",
             "compliance horizon must lie in 1..730 days")
    horizon_found: list[HorizonLine] = []
    for horizon_fact in checked_clubs(facts):
        for horizon_doc in _live_documents(horizon_fact):
            if (horizon_doc.lic_doc_type not in LIC_REQUIRED_DOCUMENTS
                    or horizon_doc.lic_doc_expires_on is None):
                continue  # horizon judges dated required documents
            horizon_days_left = (horizon_doc.lic_doc_expires_on - as_of).days
            if horizon_days_left > horizon_days:
                continue  # beyond the horizon, not yet a deadline
            horizon_overdue = -horizon_days_left
            horizon_escalation = ("board" if horizon_overdue > 30
                else "compliance_lead" if horizon_overdue > 7
                else "manager" if horizon_overdue > 0 else "owner")
            horizon_found.append(HorizonLine(horizon_club=horizon_fact.lic_club,
                horizon_document=horizon_doc.lic_doc_type,
                horizon_expires_on=horizon_doc.lic_doc_expires_on,
                horizon_days_left=horizon_days_left,
                horizon_escalation=horizon_escalation,
                horizon_verdict=("overdue" if horizon_days_left < 0
                                 else "critical" if horizon_days_left <= 30 else "watch")))
    return tuple(sorted(horizon_found, key=lambda row: (row.horizon_days_left,
                                                        row.horizon_club, row.horizon_document)))
