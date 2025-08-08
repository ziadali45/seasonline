"""Volunteer training currency by role requirement.

Safeguarding and first-aid certificates expire; a volunteer
whose required certificate lapses before matchday cannot fill
the role however willing.  Expiry is judged at an explicit
matchday with a declared renewal-warning window.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _train_bad

__all__ = ("TrainingBoard", "TrainingLine", "VolunteerCert", "training_board")


class VolunteerCert(NamedTuple):
    """One volunteer's required certificate and its expiry."""

    cert_volunteer: str
    cert_role: str
    cert_name: str
    cert_expires_on: date | None


class TrainingLine(NamedTuple):
    """Currency verdict for one volunteer certificate."""

    training_line_volunteer: str
    training_line_role: str
    training_line_days_left: int | None
    training_line_verdict: str


class TrainingBoard(NamedTuple):
    """All certificates with expired and expiring counts."""

    training_lines: tuple[TrainingLine, ...]
    training_expired: int
    training_expiring_soon: int
    training_missing: int


def training_board(certs: Sequence[VolunteerCert], *, matchday: date,
                   warning_days: int = 30) -> TrainingBoard:
    """Certificate currency at one explicit matchday."""
    refuse_empty(certs, "training_no_certs", "no volunteer certificates supplied")
    _train_bad(warning_days < 0, "training_warning_negative",
               "renewal warning window cannot be negative")
    lines: list[TrainingLine] = []
    expired = expiring = missing = 0
    for cert in certs:
        days_left = ((cert.cert_expires_on - matchday).days
                     if cert.cert_expires_on is not None else None)
        verdict = ("missing" if days_left is None
                   else "expired" if days_left < 0
                   else "expiring_soon" if days_left <= warning_days
                   else "current")
        expired += verdict == "expired"
        expiring += verdict == "expiring_soon"
        missing += verdict == "missing"
        lines.append(TrainingLine(cert.cert_volunteer, cert.cert_role,
                                  days_left, verdict))
    lines.sort(key=lambda line: (line.training_line_days_left is None,
                                 line.training_line_days_left or 0))
    return TrainingBoard(tuple(lines), expired, expiring, missing)
