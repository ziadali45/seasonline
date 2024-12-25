"""Sanction severity load by division and by offence.

Split from ``tariff_consistency`` at the severity seam:
consistency audits spread against the published tariff;
these lines total the load each division imposes and
each offence attracts.  Pure functions over decided-case
facts; malformed facts refuse.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.discipline_tariff import _canonical, tariff_for
from seasonline.money import basis_points_of
from seasonline.tariff_consistency import (
    DecidedSanction,
    _checked_decided,
)


class DivisionSeverityLine(NamedTuple):
    """Total sanction load imposed by one division."""

    severity_division: str
    severity_cases: int
    severity_fines_cents: int
    severity_ban_matches: int
    severity_points_deducted: int
    severity_mean_deviation_basis_points: int
    severity_index: int
    severity_verdict: str


def division_severity_lines(cases: Sequence[DecidedSanction]) -> tuple[DivisionSeverityLine, ...]:
    """Sanction load per division, heaviest first.

    The severity index weights each case by its fine deviation
    from tariff in whole multiples, plus ten per banned match
    and twenty-five per deducted point, so bans and points --
    the sanctions that change tables -- outweigh fine drift.
    The verdict is ``heavy`` at an index of fifty or more per
    case, ``light`` under fifteen, and ``standard`` between.
    Mean deviation is fine over tariff in basis points.
    """
    severity_checked = _checked_decided(cases)
    severity_lines: list[DivisionSeverityLine] = []
    for severity_division in sorted({case.decided_division for case in severity_checked}):
        severity_mine = [case for case in severity_checked
                         if case.decided_division == severity_division]
        severity_deviations = [basis_points_of(case.decided_fine_cents,
                            tariff_for(case.decided_offence).fine_cents)
            for case in severity_mine]
        severity_index = sum(deviation // 1_000 + 10 * case.decided_matches_banned
            + 25 * case.decided_points_deducted
            for deviation, case in zip(severity_deviations, severity_mine, strict=True))
        severity_per_case = severity_index // len(severity_mine)
        severity_verdict = ("heavy" if severity_per_case >= 50
                            else "light" if severity_per_case < 15
                            else "standard")
        severity_lines.append(DivisionSeverityLine(severity_division=severity_division,
            severity_cases=len(severity_mine), severity_fines_cents=sum(
                case.decided_fine_cents for case in severity_mine), severity_ban_matches=sum(
                case.decided_matches_banned for case in severity_mine),
            severity_points_deducted=sum(case.decided_points_deducted for case in severity_mine),
            severity_mean_deviation_basis_points=(
                sum(severity_deviations) // len(severity_deviations)),
            severity_index=severity_index, severity_verdict=severity_verdict))
    return tuple(sorted(severity_lines, key=lambda row: (
        -row.severity_index, row.severity_division)))


class OffenceSeverityLine(NamedTuple):
    """Total sanction load imposed for one offence."""

    offencesev_offence: str
    offencesev_cases: int
    offencesev_divisions: tuple[str, ...]
    offencesev_fines_cents: int
    offencesev_ban_matches: int
    offencesev_points_deducted: int
    offencesev_mean_deviation_basis_points: int
    offencesev_verdict: str


def offence_severity_lines(cases: Sequence[DecidedSanction]) -> tuple[OffenceSeverityLine, ...]:
    """Sanction load per offence, most cases first.

    Mean deviation is fine over tariff in basis points.  The
    verdict is ``escalating`` when the mean sits above the
    tariff band, ``softening`` below it, and ``steady`` inside,
    so an offence drifting away from its published price in
    either direction is named.  Bans and points total beside
    the fines because they, not money, change tables.
    """
    offencesev_checked = _checked_decided(cases)
    offencesev_lines: list[OffenceSeverityLine] = []
    for offencesev_offence in sorted({_canonical(case.decided_offence)
             for case in offencesev_checked}):
        offencesev_mine = [case for case in offencesev_checked
            if _canonical(case.decided_offence) == offencesev_offence]
        offencesev_tariff = tariff_for(offencesev_offence).fine_cents
        offencesev_mean = sum(basis_points_of(case.decided_fine_cents, offencesev_tariff)
            for case in offencesev_mine) // len(offencesev_mine)
        offencesev_verdict = ("escalating" if offencesev_mean > 12_500
                              else "softening" if offencesev_mean < 7_500
                              else "steady")
        offencesev_lines.append(OffenceSeverityLine(offencesev_offence=offencesev_offence,
            offencesev_cases=len(offencesev_mine), offencesev_divisions=tuple(sorted(
                {case.decided_division for case in offencesev_mine})), offencesev_fines_cents=sum(
                case.decided_fine_cents for case in offencesev_mine), offencesev_ban_matches=sum(
                case.decided_matches_banned for case in offencesev_mine),
            offencesev_points_deducted=sum(
                case.decided_points_deducted for case in offencesev_mine),
            offencesev_mean_deviation_basis_points=offencesev_mean,
            offencesev_verdict=offencesev_verdict))
    return tuple(sorted(offencesev_lines, key=lambda row: (
        -row.offencesev_cases, row.offencesev_offence)))
