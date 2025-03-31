"""Renewal, horizon, risk, evidence and audit boards for clubs.

The second half of club licensing: when papers must be
renewed, which deadlines escalate, how much risk a club
carries across fees, discipline and eligibility, whether
the audit evidence is complete, and the composite audit
verdict.  Same facts and document states as the checklist.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.club_licensing import (
    LIC_EVIDENCE_DOCUMENTS,
    LIC_REQUIRED_DOCUMENTS,
    ClubFact,
    LicDocument,
    checked_clubs,
    document_state,
)
from seasonline.errors import refuse_input_if as _lic_bad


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


class RiskLine(NamedTuple):
    """Composite club risk across fees, discipline, eligibility."""

    risk_team_id: int  # club team the risk line judges
    risk_club: str
    risk_score: int  # summed risk legs
    risk_overdue_cents: int
    risk_oldest_overdue_days: int
    risk_open_cases: int
    risk_points_deducted: int
    risk_fines_cents: int
    risk_ineligible_cases: int
    risk_pending_registrations: int
    risk_verdict: str  # low, medium or high
    risk_reasons: tuple[str, ...]


def risk_lines(facts: Sequence[ClubFact], *, high_score: int = 50,
               medium_score: int = 20) -> tuple[RiskLine, ...]:
    """One risk score per club, every point traced to a reason.

    Arrears score by age and size (ten points overdue at
    all, ten more past thirty days, ten more past ninety,
    ten per whole 50000 cents overdue capped at thirty);
    discipline scores five per open case, two per point
    deducted and fifteen per ineligible-player case;
    eligibility scores three per pending registration.
    Reasons name each scored leg, so a high verdict can be
    argued with leg by leg rather than trusted as a number.
    """
    _lic_bad(not 1 <= medium_score < high_score <= 500, "lic_risk_scores",
             "risk scores must satisfy 1 <= medium < high <= 500")
    risk_found: list[RiskLine] = []
    for risk_fact in checked_clubs(facts):
        risk_legs: list[tuple[int, str]] = []
        if risk_fact.lic_overdue_cents:
            risk_legs.append((10, f"fees_overdue:{risk_fact.lic_overdue_cents}c"))
            risk_legs.append((min(30, risk_fact.lic_overdue_cents // 50000 * 10),
                              "arrears_size"))
            if risk_fact.lic_oldest_overdue_days > 30:
                risk_legs.append((10, f"arrears_age:{risk_fact.lic_oldest_overdue_days}d"))
            if risk_fact.lic_oldest_overdue_days > 90:
                risk_legs.append((10, "arrears_age_over_90d"))
        if risk_fact.lic_open_cases:
            risk_legs.append((5 * risk_fact.lic_open_cases,
                              f"open_cases:{risk_fact.lic_open_cases}"))
        if risk_fact.lic_points_deducted:
            risk_legs.append((2 * risk_fact.lic_points_deducted,
                              f"points_deducted:{risk_fact.lic_points_deducted}"))
        if risk_fact.lic_ineligible_cases:
            risk_legs.append((15 * risk_fact.lic_ineligible_cases,
                              f"ineligible_cases:{risk_fact.lic_ineligible_cases}"))
        if risk_fact.lic_pending_registrations:
            risk_legs.append((3 * risk_fact.lic_pending_registrations,
                              f"pending_registrations:{risk_fact.lic_pending_registrations}"))
        risk_score = sum(points for points, _reason in risk_legs)
        risk_found.append(RiskLine(risk_team_id=risk_fact.lic_team_id,
            risk_club=risk_fact.lic_club, risk_score=risk_score,
            risk_overdue_cents=risk_fact.lic_overdue_cents,
            risk_oldest_overdue_days=risk_fact.lic_oldest_overdue_days,
            risk_open_cases=risk_fact.lic_open_cases,
            risk_points_deducted=risk_fact.lic_points_deducted,
            risk_fines_cents=risk_fact.lic_fines_cents,
            risk_ineligible_cases=risk_fact.lic_ineligible_cases,
            risk_pending_registrations=risk_fact.lic_pending_registrations,
            risk_verdict=("high" if risk_score >= high_score
                          else "medium" if risk_score >= medium_score else "low"),
            risk_reasons=tuple(f"{reason}:+{points}" for points, reason in risk_legs
                               if points)))
    return tuple(sorted(risk_found, key=lambda row: (-row.risk_score, row.risk_club)))


class EvidenceLine(NamedTuple):
    """Audit evidence completeness for one club."""

    evidence_team_id: int
    evidence_club: str
    evidence_present: int
    evidence_required: int
    evidence_complete_bp: int
    evidence_states: tuple[tuple[str, str], ...]
    evidence_verdict: str
    evidence_gaps: tuple[str, ...]


def evidence_lines(facts: Sequence[ClubFact], *, as_of: date) -> tuple[EvidenceLine, ...]:
    """Required evidence documents present, dated and referenced.

    Each of the five evidence types scores only when a live
    document of the type carries both a reference and an
    issued date; a document present without either is a gap
    named for what it lacks, and an expired document is a
    gap however complete its paperwork.  Completeness is
    basis points of the five types, floored.
    """
    evidence_found: list[EvidenceLine] = []
    for evidence_fact in checked_clubs(facts):
        evidence_states: list[tuple[str, str]] = []
        evidence_gaps: list[str] = []
        evidence_present = 0
        for evidence_kind in LIC_EVIDENCE_DOCUMENTS:
            evidence_state = document_state(evidence_fact, evidence_kind, as_of=as_of)
            evidence_states.append((evidence_kind, evidence_state))
            evidence_live = [doc for doc in _live_documents(evidence_fact)
                             if doc.lic_doc_type == evidence_kind]
            if evidence_state in ("missing", "expired"):
                evidence_gaps.append(f"{evidence_kind}:{evidence_state}")
            elif not any(doc.lic_doc_has_reference and doc.lic_doc_has_issued
                         for doc in evidence_live):
                evidence_gaps.append(f"{evidence_kind}:unreferenced")
            evidence_present += 1 if evidence_state in ("valid", "expiring") and any(
                doc.lic_doc_has_reference and doc.lic_doc_has_issued
                for doc in evidence_live) else 0
        evidence_found.append(EvidenceLine(evidence_team_id=evidence_fact.lic_team_id,
            evidence_club=evidence_fact.lic_club, evidence_present=evidence_present,
            evidence_required=len(LIC_EVIDENCE_DOCUMENTS),
            evidence_complete_bp=evidence_present * 10000 // len(LIC_EVIDENCE_DOCUMENTS),
            evidence_states=tuple(evidence_states),
            evidence_verdict=("complete" if evidence_present == len(LIC_EVIDENCE_DOCUMENTS)
                              else "partial" if evidence_present else "missing"),
            evidence_gaps=tuple(evidence_gaps)))
    return tuple(sorted(evidence_found, key=lambda row: (row.evidence_complete_bp,
                                                         row.evidence_club)))
