"""Tariff consistency audit: same offence, differing sanctions.

The published tariff prices an offence once; decided cases show
what divisions actually imposed.  This module audits decided
sanctions offence by offence -- spread of fines, bans and points
across divisions, deviation from the tariff in basis points --
so a division quietly fining double its neighbour for the same
offence is a named line, not an anecdote.  Pure functions over
caller-supplied decided-case facts; malformed facts refuse.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.discipline_tariff import _canonical, tariff_for
from seasonline.errors import refuse_input_if as _tariff_bad
from seasonline.money import basis_points_of


class DecidedSanction(NamedTuple):
    """One decided case: offence, division and sanction imposed."""

    decided_case_id: int
    decided_offence: str
    decided_division: str
    decided_fine_cents: int
    decided_matches_banned: int
    decided_points_deducted: int


class OffenceConsistencyLine(NamedTuple):
    """Sanction spread for one offence across every division."""

    consistency_offence: str
    consistency_cases: int
    consistency_divisions: tuple[str, ...]
    consistency_tariff_fine_cents: int
    consistency_min_fine_cents: int
    consistency_max_fine_cents: int
    consistency_mean_fine_cents: int
    consistency_fine_spread_basis_points: int
    consistency_ban_spread: int
    consistency_points_spread: int
    consistency_verdict: str


def _checked_decided(cases: Sequence[DecidedSanction]) -> tuple[DecidedSanction, ...]:
    """Decided cases validated; unknown offences refuse via tariff."""
    _tariff_bad(not cases, "tariff_cases_empty", "at least one decided case is required")
    _tariff_bad(any(case.decided_case_id < 1 for case in cases),
                "tariff_case_id", "decided case id must be positive")
    _tariff_bad(len({case.decided_case_id for case in cases}) != len(cases),
                "tariff_case_duplicate", "decided case ids must be unique")
    _tariff_bad(any(not case.decided_division.strip() for case in cases),
                "tariff_division_blank", "decided division must be named")
    _tariff_bad(any(case.decided_fine_cents < 0 for case in cases),
                "tariff_fine_negative", "decided fine must not be negative")
    _tariff_bad(any(not 0 <= case.decided_matches_banned <= 100
                    for case in cases),
                "tariff_ban_range", "decided ban must lie in 0..100 matches")
    _tariff_bad(any(not 0 <= case.decided_points_deducted <= 30
                    for case in cases), "tariff_points_range", "decided points must lie in 0..30")
    for case in cases:
        tariff_for(case.decided_offence)  # unknown offence: typed refusal
    return tuple(cases)


def offence_consistency_lines(cases: Sequence[DecidedSanction], *, spread_tolerance_bp: int = 2500
                              ) -> tuple[OffenceConsistencyLine, ...]:
    """Per-offence sanction spread across divisions, worst first.

    Fine spread is (max - min) as basis points of the tariff
    fine, floored once, so offences with different tariff levels
    compare on one scale.  The verdict is ``inconsistent`` when
    the fine spread beats ``spread_tolerance_bp`` or bans/points
    differ at all across divisions for the same offence -- a ban
    is not a price, so no tolerance band applies to it --
    ``single_division`` when only one division decided the
    offence (nothing to compare), and ``consistent`` otherwise.
    """
    _tariff_bad(not 0 <= spread_tolerance_bp <= 100_000, "tariff_spread_tolerance",
                "spread tolerance must lie in 0..100000bp")
    consistency_cases = _checked_decided(cases)
    consistency_lines: list[OffenceConsistencyLine] = []
    for consistency_offence in sorted({_canonical(case.decided_offence)
             for case in consistency_cases}):
        consistency_mine = [case for case in consistency_cases
                            if _canonical(case.decided_offence)
                            == consistency_offence]
        consistency_tariff = tariff_for(consistency_offence)
        consistency_fines = [case.decided_fine_cents
                             for case in consistency_mine]
        consistency_spread_bp = basis_points_of(max(consistency_fines) - min(consistency_fines),
            consistency_tariff.fine_cents)
        consistency_ban_spread = (max(case.decided_matches_banned for case in consistency_mine)
            - min(case.decided_matches_banned for case in consistency_mine))
        consistency_points_spread = (max(case.decided_points_deducted for case in consistency_mine)
            - min(case.decided_points_deducted for case in consistency_mine))
        consistency_divisions = tuple(sorted({case.decided_division for case in consistency_mine}))
        consistency_verdict = ("single_division" if len(consistency_divisions) == 1
            else "inconsistent" if consistency_spread_bp > spread_tolerance_bp
            or consistency_ban_spread or consistency_points_spread
            else "consistent")
        consistency_lines.append(OffenceConsistencyLine(consistency_offence=consistency_offence,
            consistency_cases=len(consistency_mine), consistency_divisions=consistency_divisions,
            consistency_tariff_fine_cents=consistency_tariff.fine_cents,
            consistency_min_fine_cents=min(consistency_fines),
            consistency_max_fine_cents=max(consistency_fines),
            consistency_mean_fine_cents=(sum(consistency_fines)
                                         // len(consistency_fines)),
            consistency_fine_spread_basis_points=consistency_spread_bp,
            consistency_ban_spread=consistency_ban_spread,
            consistency_points_spread=consistency_points_spread,
            consistency_verdict=consistency_verdict))
    consistency_rank = {"inconsistent": 0, "consistent": 1, "single_division": 2}
    return tuple(sorted(consistency_lines, key=lambda row: (
        consistency_rank[row.consistency_verdict], -row.consistency_fine_spread_basis_points,
        row.consistency_offence)))


class AppealDeviation(NamedTuple):
    """One appeal judged against the tariff for its offence."""

    deviation_case_id: int
    deviation_offence: str
    deviation_division: str
    deviation_outcome: str
    deviation_fine_before_cents: int
    deviation_fine_after_cents: int
    deviation_tariff_fine_cents: int
    deviation_before_basis_points: int
    deviation_after_basis_points: int
    deviation_verdict: str


_APPEAL_OUTCOMES = ("upheld", "rejected", "withdrawn")


def appeal_deviation_lines(cases: Sequence[DecidedSanction], appeals: Sequence[tuple[int, str, int]]
                           ) -> tuple[AppealDeviation, ...]:
    """Appeal outcomes tracked against tariff deviation.

    Each appeal is ``(case_id, outcome, fine_after_cents)``: the
    fine standing after the appeal (the original fine when the
    appeal was rejected or withdrawn, the reduced fine when
    upheld).  Deviation is fine over tariff in basis points, so
    10000bp is exactly tariff.  The verdict is ``corrected`` when
    an upheld appeal lands within a quarter of tariff after
    starting outside it, ``still_deviant`` when the standing
    fine remains outside that band, ``at_tariff`` inside it, and
    ``increased`` when an appeal somehow leaves a larger fine --
    named, never netted away.  Appeals naming unknown cases, or
    two appeals for one case, refuse.
    """
    deviation_cases = {case.decided_case_id: case
                       for case in _checked_decided(cases)}
    _tariff_bad(not appeals, "tariff_appeals_empty", "at least one appeal is required")
    _tariff_bad(len({appeal[0] for appeal in appeals}) != len(appeals),
                "tariff_appeal_duplicate", "one appeal per decided case")
    deviation_lines: list[AppealDeviation] = []
    for deviation_case_id, deviation_outcome, deviation_after in appeals:
        _tariff_bad(deviation_case_id not in deviation_cases, "tariff_appeal_unknown_case",
                    f"appeal names unknown case {deviation_case_id}")
        _tariff_bad(deviation_outcome not in _APPEAL_OUTCOMES, "tariff_appeal_outcome",
                    f"appeal outcome must be one of {_APPEAL_OUTCOMES}")
        _tariff_bad(deviation_after < 0, "tariff_appeal_fine_negative",
                    "fine after appeal must not be negative")
        deviation_case = deviation_cases[deviation_case_id]
        deviation_tariff = tariff_for(deviation_case.decided_offence)
        deviation_before_bp = basis_points_of(
            deviation_case.decided_fine_cents, deviation_tariff.fine_cents)
        deviation_after_bp = basis_points_of(deviation_after, deviation_tariff.fine_cents)
        deviation_inside = 7_500 <= deviation_after_bp <= 12_500
        deviation_verdict = ("increased" if deviation_after > deviation_case.decided_fine_cents
            else "corrected" if deviation_outcome == "upheld"
            and deviation_inside
            and not 7_500 <= deviation_before_bp <= 12_500
            else "at_tariff" if deviation_inside else "still_deviant")
        deviation_lines.append(AppealDeviation(deviation_case_id=deviation_case_id,
            deviation_offence=_canonical(deviation_case.decided_offence),
            deviation_division=deviation_case.decided_division, deviation_outcome=deviation_outcome,
            deviation_fine_before_cents=deviation_case.decided_fine_cents,
            deviation_fine_after_cents=deviation_after,
            deviation_tariff_fine_cents=deviation_tariff.fine_cents,
            deviation_before_basis_points=deviation_before_bp,
            deviation_after_basis_points=deviation_after_bp, deviation_verdict=deviation_verdict))
    deviation_rank = {"increased": 0, "still_deviant": 1, "corrected": 2, "at_tariff": 3}
    return tuple(sorted(deviation_lines, key=lambda row: (
        deviation_rank[row.deviation_verdict], row.deviation_case_id)))


class DivisionTariffLine(NamedTuple):
    """One division's sanctioning against the published tariff."""

    division_name: str
    division_cases: int
    division_mean_deviation_basis_points: int
    division_above_tariff: int
    division_below_tariff: int
    division_at_tariff: int
    division_worst_deviation_basis_points: int
    division_verdict: str


def division_tariff_lines(cases: Sequence[DecidedSanction], *, tolerance_bp: int = 2500
                          ) -> tuple[DivisionTariffLine, ...]:
    """Per-division deviation from tariff across decided cases.

    Deviation per case is fine over tariff in basis points; the
    mean is floored once over the division's cases.  A case is
    above tariff beyond ``tolerance_bp`` over 10000bp, below
    symmetrically, and at tariff inside the band.  The verdict
    is ``harsh`` when the mean sits above the band, ``lenient``
    below it, and ``aligned`` inside it -- a division can be
    consistently harsh even when every offence looks consistent
    across divisions, which is exactly what this line catches.
    Rows sort worst mean deviation from tariff first.
    """
    _tariff_bad(not 0 <= tolerance_bp <= 10_000, "tariff_division_tolerance",
                "division tolerance must lie in 0..10000bp")
    division_cases = _checked_decided(cases)
    division_lines: list[DivisionTariffLine] = []
    for division_name in sorted({case.decided_division
                                 for case in division_cases}):
        division_mine = [case for case in division_cases
                         if case.decided_division == division_name]
        division_deviations = [basis_points_of(case.decided_fine_cents,
                            tariff_for(case.decided_offence).fine_cents)
            for case in division_mine]
        division_mean = (sum(division_deviations)
                         // len(division_deviations))
        division_above = sum(1 for deviation in division_deviations
                             if deviation > 10_000 + tolerance_bp)
        division_below = sum(1 for deviation in division_deviations
                             if deviation < 10_000 - tolerance_bp)
        division_verdict = ("harsh" if division_mean > 10_000 + tolerance_bp
            else "lenient" if division_mean < 10_000 - tolerance_bp
            else "aligned")
        division_lines.append(DivisionTariffLine(
            division_name=division_name, division_cases=len(division_mine),
            division_mean_deviation_basis_points=division_mean,
            division_above_tariff=division_above, division_below_tariff=division_below,
            division_at_tariff=(len(division_mine) - division_above
                                - division_below), division_worst_deviation_basis_points=max(
                division_deviations, key=lambda deviation:
                abs(deviation - 10_000)), division_verdict=division_verdict))
    return tuple(sorted(division_lines, key=lambda row: (
        -abs(row.division_mean_deviation_basis_points - 10_000), row.division_name)))


class OffenceDivisionCell(NamedTuple):
    """One offence inside one division: the consistency matrix cell."""

    cell_offence: str
    cell_division: str
    cell_cases: int
    cell_mean_fine_cents: int
    cell_mean_deviation_basis_points: int
    cell_mean_ban_matches: int
    cell_verdict: str


def offence_division_matrix(cases: Sequence[DecidedSanction], *, tolerance_bp: int = 2500
                            ) -> tuple[OffenceDivisionCell, ...]:
    """Offence-by-division matrix behind the consistency lines.

    The offence lines say an offence is inconsistent; the matrix
    says which division drives it.  Each cell's mean fine is
    judged against the tariff: ``above`` beyond the tolerance
    band over tariff, ``below`` symmetrically, ``at`` inside.
    Mean ban is floored whole matches beside the exact case
    count, so a one-case cell is never read as a trend.  Cells
    sort offence, then worst deviation, then division.
    """
    _tariff_bad(not 0 <= tolerance_bp <= 10_000, "tariff_matrix_tolerance",
                "matrix tolerance must lie in 0..10000bp")
    matrix_cases = _checked_decided(cases)
    matrix_cells: list[OffenceDivisionCell] = []
    matrix_keys = sorted({(_canonical(case.decided_offence), case.decided_division)
                          for case in matrix_cases})
    for matrix_offence, matrix_division in matrix_keys:
        matrix_mine = [case for case in matrix_cases
                       if _canonical(case.decided_offence) == matrix_offence
                       and case.decided_division == matrix_division]
        matrix_tariff = tariff_for(matrix_offence)
        matrix_mean_fine = (sum(case.decided_fine_cents
                                for case in matrix_mine)
                            // len(matrix_mine))
        matrix_deviation = basis_points_of(matrix_mean_fine, matrix_tariff.fine_cents)
        matrix_verdict = ("above" if matrix_deviation > 10_000 + tolerance_bp
            else "below" if matrix_deviation < 10_000 - tolerance_bp
            else "at")
        matrix_cells.append(OffenceDivisionCell(
            cell_offence=matrix_offence, cell_division=matrix_division, cell_cases=len(matrix_mine),
            cell_mean_fine_cents=matrix_mean_fine,
            cell_mean_deviation_basis_points=matrix_deviation,
            cell_mean_ban_matches=(sum(case.decided_matches_banned
                                       for case in matrix_mine)
                                   // len(matrix_mine)), cell_verdict=matrix_verdict))
    return tuple(sorted(matrix_cells, key=lambda row: (row.cell_offence,
        -abs(row.cell_mean_deviation_basis_points - 10_000), row.cell_division)))


class DivisionAppealLine(NamedTuple):
    """Appeal outcomes inside one division against tariff."""

    appealdivision_name: str
    appealdivision_appeals: int
    appealdivision_upheld: int
    appealdivision_rejected: int
    appealdivision_withdrawn: int
    appealdivision_upheld_basis_points: int
    appealdivision_corrected: int
    appealdivision_still_deviant: int
    appealdivision_verdict: str


def division_appeal_lines(deviations: Sequence[AppealDeviation]) -> tuple[DivisionAppealLine, ...]:
    """Per-division appeal summary from deviation lines.

    Upheld share is basis points of the division's decided
    appeals.  The verdict is ``appeal_prone`` when half or more
    of a division's appeals are upheld -- its original sanctions
    keep failing review -- ``deviant`` when any standing fine
    remains outside the tariff band, and ``aligned`` otherwise.
    Rows sort worst verdict first, then most appeals.
    """
    _tariff_bad(not deviations, "tariff_deviations_empty",
                "at least one appeal deviation is required")
    appealdivision_lines: list[DivisionAppealLine] = []
    for appealdivision_name in sorted({row.deviation_division
                                       for row in deviations}):
        appealdivision_mine = [row for row in deviations
                               if row.deviation_division
                               == appealdivision_name]
        appealdivision_upheld = sum(1 for row in appealdivision_mine
            if row.deviation_outcome == "upheld")
        appealdivision_share = basis_points_of(appealdivision_upheld, len(appealdivision_mine))
        appealdivision_deviant = sum(1 for row in appealdivision_mine
            if row.deviation_verdict == "still_deviant")
        appealdivision_verdict = ("appeal_prone" if appealdivision_share >= 5_000
            else "deviant" if appealdivision_deviant else "aligned")
        appealdivision_lines.append(DivisionAppealLine(appealdivision_name=appealdivision_name,
            appealdivision_appeals=len(appealdivision_mine),
            appealdivision_upheld=appealdivision_upheld, appealdivision_rejected=sum(
                1 for row in appealdivision_mine
                if row.deviation_outcome == "rejected"), appealdivision_withdrawn=sum(
                1 for row in appealdivision_mine
                if row.deviation_outcome == "withdrawn"),
            appealdivision_upheld_basis_points=appealdivision_share, appealdivision_corrected=sum(
                1 for row in appealdivision_mine
                if row.deviation_verdict == "corrected"),
            appealdivision_still_deviant=appealdivision_deviant,
            appealdivision_verdict=appealdivision_verdict))
    appealdivision_rank = {"appeal_prone": 0, "deviant": 1, "aligned": 2}
    return tuple(sorted(appealdivision_lines, key=lambda row: (
        appealdivision_rank[row.appealdivision_verdict],
        -row.appealdivision_appeals, row.appealdivision_name)))


class TariffSummary(NamedTuple):
    """Season-level tariff consistency across divisions."""

    tariffsummary_cases: int
    tariffsummary_offences: int
    tariffsummary_divisions: int
    tariffsummary_inconsistent_offences: int
    tariffsummary_harsh_divisions: int
    tariffsummary_lenient_divisions: int
    tariffsummary_worst_offence: str
    tariffsummary_worst_spread_basis_points: int
    tariffsummary_verdict: str


def tariff_summary(cases: Sequence[DecidedSanction], *,
                   spread_tolerance_bp: int = 2500) -> TariffSummary:
    """One-line tariff verdict composing offence and division lines.

    The verdict is ``inconsistent`` when any offence spreads
    beyond tolerance or bans differ, ``skewed`` when no offence
    is inconsistent but a division sanctions harshly or
    leniently against tariff, and ``consistent`` otherwise.
    The worst offence is the largest fine spread, ties to the
    alphabetically first offence.
    """
    tariffsummary_offences = offence_consistency_lines(
        cases, spread_tolerance_bp=spread_tolerance_bp)
    tariffsummary_divisions = division_tariff_lines(cases)
    tariffsummary_worst = max(
        tariffsummary_offences,
        key=lambda row: (row.consistency_fine_spread_basis_points,
                         tuple(-ord(char)
                               for char in row.consistency_offence)))
    tariffsummary_inconsistent = sum(
        1 for row in tariffsummary_offences
        if row.consistency_verdict == "inconsistent")
    tariffsummary_harsh = sum(
        1 for row in tariffsummary_divisions
        if row.division_verdict == "harsh")
    tariffsummary_lenient = sum(
        1 for row in tariffsummary_divisions
        if row.division_verdict == "lenient")
    tariffsummary_verdict = (
        "inconsistent" if tariffsummary_inconsistent
        else "skewed" if tariffsummary_harsh or tariffsummary_lenient
        else "consistent")
    return TariffSummary(
        tariffsummary_cases=sum(row.consistency_cases
                                for row in tariffsummary_offences),
        tariffsummary_offences=len(tariffsummary_offences),
        tariffsummary_divisions=len(tariffsummary_divisions),
        tariffsummary_inconsistent_offences=tariffsummary_inconsistent,
        tariffsummary_harsh_divisions=tariffsummary_harsh,
        tariffsummary_lenient_divisions=tariffsummary_lenient,
        tariffsummary_worst_offence=tariffsummary_worst.consistency_offence,
        tariffsummary_worst_spread_basis_points=(
            tariffsummary_worst.consistency_fine_spread_basis_points),
        tariffsummary_verdict=tariffsummary_verdict)


class FineCollectionLine(NamedTuple):
    """Fines imposed, paid and waived for one offence."""

    collection_offence: str
    collection_cases: int
    collection_imposed_cents: int
    collection_paid_cents: int
    collection_waived_cents: int
    collection_outstanding_cents: int
    collection_collected_basis_points: int
    collection_verdict: str


def fine_collection_lines(
        fines: Sequence[tuple[str, int, int, int]]
        ) -> tuple[FineCollectionLine, ...]:
    """Fine collection per offence from (offence, imposed, paid, waived).

    Outstanding is imposed minus paid minus waived, signed: a
    negative outstanding means more was collected or waived than
    imposed and is named ``over_collected``, never clamped to
    zero.  Collected share is paid over imposed in basis
    points.  The verdict is ``settled`` with nothing
    outstanding, ``collecting`` at half or more collected, and
    ``arrears`` below that.  Rows sort worst verdict, then
    largest outstanding.
    """
    _tariff_bad(not fines, "collection_fines_empty",
                "at least one fine record is required")
    collection_lines: list[FineCollectionLine] = []
    for collection_offence in sorted({_canonical(fine[0]) for fine in fines}):
        collection_mine = [fine for fine in fines
                           if _canonical(fine[0]) == collection_offence]
        tariff_for(collection_offence)  # unknown offence refuses
        _tariff_bad(any(min(fine[1], fine[2], fine[3]) < 0
                        for fine in collection_mine),
                    "collection_amount_negative",
                    "fine amounts must not be negative")
        collection_imposed = sum(fine[1] for fine in collection_mine)
        collection_paid = sum(fine[2] for fine in collection_mine)
        collection_waived = sum(fine[3] for fine in collection_mine)
        collection_outstanding = (collection_imposed - collection_paid
                                  - collection_waived)
        collection_share = basis_points_of(collection_paid,
                                           collection_imposed)
        collection_verdict = (
            "over_collected" if collection_outstanding < 0
            else "settled" if collection_outstanding == 0
            else "collecting" if collection_share >= 5_000
            else "arrears")
        collection_lines.append(FineCollectionLine(
            collection_offence=collection_offence,
            collection_cases=len(collection_mine),
            collection_imposed_cents=collection_imposed,
            collection_paid_cents=collection_paid,
            collection_waived_cents=collection_waived,
            collection_outstanding_cents=collection_outstanding,
            collection_collected_basis_points=collection_share,
            collection_verdict=collection_verdict))
    collection_rank = {"over_collected": 0, "arrears": 1,
                       "collecting": 2, "settled": 3}
    return tuple(sorted(collection_lines, key=lambda row: (
        collection_rank[row.collection_verdict],
        -row.collection_outstanding_cents, row.collection_offence)))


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


def division_severity_lines(
        cases: Sequence[DecidedSanction]) -> tuple[DivisionSeverityLine, ...]:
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
    for severity_division in sorted(
            {case.decided_division for case in severity_checked}):
        severity_mine = [case for case in severity_checked
                         if case.decided_division == severity_division]
        severity_deviations = [
            basis_points_of(case.decided_fine_cents,
                            tariff_for(case.decided_offence).fine_cents)
            for case in severity_mine]
        severity_index = sum(
            deviation // 1_000 + 10 * case.decided_matches_banned
            + 25 * case.decided_points_deducted
            for deviation, case in zip(severity_deviations,
                                       severity_mine, strict=True))
        severity_per_case = severity_index // len(severity_mine)
        severity_verdict = ("heavy" if severity_per_case >= 50
                            else "light" if severity_per_case < 15
                            else "standard")
        severity_lines.append(DivisionSeverityLine(
            severity_division=severity_division,
            severity_cases=len(severity_mine),
            severity_fines_cents=sum(
                case.decided_fine_cents for case in severity_mine),
            severity_ban_matches=sum(
                case.decided_matches_banned for case in severity_mine),
            severity_points_deducted=sum(
                case.decided_points_deducted for case in severity_mine),
            severity_mean_deviation_basis_points=(
                sum(severity_deviations) // len(severity_deviations)),
            severity_index=severity_index,
            severity_verdict=severity_verdict))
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


def offence_severity_lines(
        cases: Sequence[DecidedSanction]) -> tuple[OffenceSeverityLine, ...]:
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
    for offencesev_offence in sorted(
            {_canonical(case.decided_offence)
             for case in offencesev_checked}):
        offencesev_mine = [
            case for case in offencesev_checked
            if _canonical(case.decided_offence) == offencesev_offence]
        offencesev_tariff = tariff_for(offencesev_offence).fine_cents
        offencesev_mean = sum(
            basis_points_of(case.decided_fine_cents, offencesev_tariff)
            for case in offencesev_mine) // len(offencesev_mine)
        offencesev_verdict = ("escalating" if offencesev_mean > 12_500
                              else "softening" if offencesev_mean < 7_500
                              else "steady")
        offencesev_lines.append(OffenceSeverityLine(
            offencesev_offence=offencesev_offence,
            offencesev_cases=len(offencesev_mine),
            offencesev_divisions=tuple(sorted(
                {case.decided_division for case in offencesev_mine})),
            offencesev_fines_cents=sum(
                case.decided_fine_cents for case in offencesev_mine),
            offencesev_ban_matches=sum(
                case.decided_matches_banned for case in offencesev_mine),
            offencesev_points_deducted=sum(
                case.decided_points_deducted for case in offencesev_mine),
            offencesev_mean_deviation_basis_points=offencesev_mean,
            offencesev_verdict=offencesev_verdict))
    return tuple(sorted(offencesev_lines, key=lambda row: (
        -row.offencesev_cases, row.offencesev_offence)))
