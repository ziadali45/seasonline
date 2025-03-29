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
