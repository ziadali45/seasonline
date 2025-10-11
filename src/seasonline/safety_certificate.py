"""Safety certificate currency for venue stands.

Each stand's safety certificate expires on a declared date;
hosting after expiry is refused by this board's verdict, and
renewal lead time is judged against a declared warning window
so renewal starts before the certificate lapses mid-season.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _cert_bad

__all__ = ("CertificateBoard", "CertificateLine", "StandCertificate",
           "certificate_board")


class StandCertificate(NamedTuple):
    """One stand's safety certificate and expiry."""

    cert_stand: str
    cert_reference: str
    cert_expires_on: date


class CertificateLine(NamedTuple):
    """Currency verdict for one stand certificate."""

    certificate_line_stand: str
    certificate_line_days_left: int
    certificate_line_verdict: str


class CertificateBoard(NamedTuple):
    """All stands with expired and renewing counts."""

    certificate_lines: tuple[CertificateLine, ...]
    certificate_expired: int
    certificate_renew_soon: int
    certificate_earliest_expiry: date


def certificate_board(certs: Sequence[StandCertificate], *, as_of: date,
                      season_ends_on: date,
                      warning_days: int = 60) -> CertificateBoard:
    """Certificate currency through the season end."""
    refuse_empty(certs, "certificate_no_stands",
                 "no stand certificates declared")
    _cert_bad(season_ends_on < as_of, "certificate_season_inverted",
              "season ends before the as-of date")
    lines: list[CertificateLine] = []
    expired = renew_soon = 0
    for cert in certs:
        days_left = (cert.cert_expires_on - as_of).days
        verdict = ("expired" if days_left < 0
                   else "expires_mid_season"
                   if cert.cert_expires_on < season_ends_on
                   else "renew_soon" if days_left <= warning_days
                   else "current")
        expired += verdict == "expired"
        renew_soon += verdict in ("expires_mid_season", "renew_soon")
        lines.append(CertificateLine(cert.cert_stand, days_left, verdict))
    lines.sort(key=lambda line: line.certificate_line_days_left)
    return CertificateBoard(
        tuple(lines), expired, renew_soon,
        min(cert.cert_expires_on for cert in certs))
