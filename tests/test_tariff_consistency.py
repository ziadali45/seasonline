"""Tariff consistency audit: exact spreads, verdicts and refusals."""

from seasonline.errors import InputError
from seasonline.tariff_consistency import (
    DecidedSanction,
    offence_consistency_lines,
)
from tests.factories import refused


def _case(case_id: int, offence: str, division: str, fine: int,
          ban: int = 0, points: int = 0) -> DecidedSanction:
    return DecidedSanction(decided_case_id=case_id, decided_offence=offence,
                           decided_division=division, decided_fine_cents=fine,
                           decided_matches_banned=ban, decided_points_deducted=points)


CASES = (_case(1, "violent-conduct", "Premier", 15_000, ban=3),
    _case(2, "violent_conduct", "Championship", 30_000, ban=3),
    _case(3, "dissent", "Premier", 2_500, ban=1), _case(4, "dissent", "Championship", 2_600, ban=1),
    _case(5, "spitting", "Premier", 25_000, ban=6),)


def test_consistency_lines_exact() -> None:
    lines = offence_consistency_lines(CASES)
    assert [(row.consistency_offence, row.consistency_cases,
             row.consistency_divisions, row.consistency_tariff_fine_cents,
             row.consistency_min_fine_cents, row.consistency_max_fine_cents,
             row.consistency_mean_fine_cents, row.consistency_fine_spread_basis_points,
             row.consistency_ban_spread, row.consistency_points_spread,
             row.consistency_verdict) for row in lines] == [
        ("violent_conduct", 2, ("Championship", "Premier"), 15_000,
         15_000, 30_000, 22_500, 10_000, 0, 0, "inconsistent"),
        ("dissent", 2, ("Championship", "Premier"), 2_500,
         2_500, 2_600, 2_550, 400, 0, 0, "consistent"), ("spitting", 1, ("Premier",), 25_000,
         25_000, 25_000, 25_000, 0, 0, 0, "single_division")]


def test_ban_spread_alone_is_inconsistent() -> None:
    lines = offence_consistency_lines((_case(1, "dissent", "Premier", 2_500, ban=1),
        _case(2, "dissent", "Championship", 2_500, ban=2)))
    assert (lines[0].consistency_ban_spread, lines[0].consistency_verdict) == (1, "inconsistent")
    tolerant = offence_consistency_lines(CASES, spread_tolerance_bp=10_000)
    assert tolerant[0].consistency_verdict == "consistent"


def test_consistency_refusals() -> None:
    with refused("tariff_cases_empty", InputError):
        offence_consistency_lines(())
    with refused("tariff_case_duplicate", InputError):
        offence_consistency_lines((CASES[0], CASES[0]))
    with refused("tariff_division_blank", InputError):
        offence_consistency_lines((_case(9, "dissent", " ", 100),))
    with refused("tariff_fine_negative", InputError):
        offence_consistency_lines((_case(9, "dissent", "Premier", -1),))
    with refused("tariff_ban_range", InputError):
        offence_consistency_lines((_case(9, "dissent", "Premier", 0, ban=101),))
    with refused("tariff_points_range", InputError):
        offence_consistency_lines((_case(9, "dissent", "Premier", 0, points=31),))
    with refused("unknown_offence", InputError):
        offence_consistency_lines((_case(9, "time-wasting", "Premier", 0),))
    with refused("tariff_spread_tolerance", InputError):
        offence_consistency_lines(CASES, spread_tolerance_bp=-1)


def test_appeal_deviation_verdicts() -> None:
    from seasonline.tariff_consistency import appeal_deviation_lines

    lines = appeal_deviation_lines(CASES, ((2, "upheld", 15_000), (1, "rejected", 15_000),
        (5, "upheld", 40_000), (3, "withdrawn", 2_500)))
    assert [(row.deviation_case_id, row.deviation_offence,
             row.deviation_outcome, row.deviation_before_basis_points,
             row.deviation_after_basis_points, row.deviation_verdict)
            for row in lines] == [(5, "spitting", "upheld", 10_000, 16_000, "increased"),
        (2, "violent_conduct", "upheld", 20_000, 10_000, "corrected"),
        (1, "violent_conduct", "rejected", 10_000, 10_000, "at_tariff"),
        (3, "dissent", "withdrawn", 10_000, 10_000, "at_tariff")]
    deviant = appeal_deviation_lines(CASES, ((2, "rejected", 30_000),))
    assert deviant[0].deviation_verdict == "still_deviant"


def test_appeal_deviation_refusals() -> None:
    from seasonline.tariff_consistency import appeal_deviation_lines

    with refused("tariff_appeals_empty", InputError):
        appeal_deviation_lines(CASES, ())
    with refused("tariff_appeal_duplicate", InputError):
        appeal_deviation_lines(CASES, ((1, "upheld", 0), (1, "upheld", 0)))
    with refused("tariff_appeal_unknown_case", InputError):
        appeal_deviation_lines(CASES, ((99, "upheld", 0),))
    with refused("tariff_appeal_outcome", InputError):
        appeal_deviation_lines(CASES, ((1, "lodged", 0),))
    with refused("tariff_appeal_fine_negative", InputError):
        appeal_deviation_lines(CASES, ((1, "upheld", -5),))


def test_division_tariff_lines_exact() -> None:
    from seasonline.tariff_consistency import division_tariff_lines

    lines = division_tariff_lines(CASES)
    assert [(row.division_name, row.division_cases, row.division_mean_deviation_basis_points,
             row.division_above_tariff, row.division_below_tariff, row.division_at_tariff,
             row.division_worst_deviation_basis_points, row.division_verdict) for row in lines] == [
        ("Championship", 2, 15_200, 1, 0, 1, 20_000, "harsh"),
        ("Premier", 3, 10_000, 0, 0, 3, 10_000, "aligned")]
    lenient = division_tariff_lines((_case(1, "dissent", "Premier", 1_000, ban=1),
        _case(2, "dissent", "Premier", 1_250, ban=1)))
    assert (lenient[0].division_mean_deviation_basis_points,
            lenient[0].division_verdict) == (4_500, "lenient")
    with refused("tariff_division_tolerance", InputError):
        division_tariff_lines(CASES, tolerance_bp=10_001)


def test_offence_division_matrix_exact() -> None:
    from seasonline.tariff_consistency import offence_division_matrix

    cells = offence_division_matrix(CASES)
    assert [(row.cell_offence, row.cell_division, row.cell_cases, row.cell_mean_fine_cents,
             row.cell_mean_deviation_basis_points, row.cell_mean_ban_matches, row.cell_verdict)
            for row in cells] == [("dissent", "Championship", 1, 2_600, 10_400, 1, "at"),
        ("dissent", "Premier", 1, 2_500, 10_000, 1, "at"),
        ("spitting", "Premier", 1, 25_000, 10_000, 6, "at"),
        ("violent_conduct", "Championship", 1, 30_000, 20_000, 3, "above"),
        ("violent_conduct", "Premier", 1, 15_000, 10_000, 3, "at")]
    below = offence_division_matrix((_case(1, "dissent", "Premier", 1_000, ban=1),
        _case(2, "dissent", "Premier", 1_500, ban=2)))
    assert (below[0].cell_mean_fine_cents, below[0].cell_mean_ban_matches,
            below[0].cell_verdict) == (1_250, 1, "below")
    with refused("tariff_matrix_tolerance", InputError):
        offence_division_matrix(CASES, tolerance_bp=-1)


def test_division_appeal_lines_exact() -> None:
    from seasonline.tariff_consistency import (
        appeal_deviation_lines,
        division_appeal_lines,
    )

    deviations = appeal_deviation_lines(CASES, ((2, "upheld", 15_000), (4, "upheld", 0),
        (1, "rejected", 15_000), (3, "withdrawn", 2_500)))
    lines = division_appeal_lines(deviations)
    assert [(row.appealdivision_name, row.appealdivision_appeals,
             row.appealdivision_upheld, row.appealdivision_rejected, row.appealdivision_withdrawn,
             row.appealdivision_upheld_basis_points, row.appealdivision_corrected,
             row.appealdivision_still_deviant, row.appealdivision_verdict) for row in lines] == [
        ("Championship", 2, 2, 0, 0, 10_000, 1, 1, "appeal_prone"),
        ("Premier", 2, 0, 1, 1, 0, 0, 0, "aligned")]
    with refused("tariff_deviations_empty", InputError):
        division_appeal_lines(())


def test_tariff_summary_exact() -> None:
    from seasonline.tariff_consistency import tariff_summary

    summary = tariff_summary(CASES)
    assert (summary.tariffsummary_cases, summary.tariffsummary_offences,
            summary.tariffsummary_divisions, summary.tariffsummary_inconsistent_offences,
            summary.tariffsummary_harsh_divisions, summary.tariffsummary_lenient_divisions,
            summary.tariffsummary_worst_offence, summary.tariffsummary_worst_spread_basis_points,
            summary.tariffsummary_verdict) == (
        5, 3, 2, 1, 1, 0, "violent_conduct", 10_000, "inconsistent")
    aligned = tariff_summary((_case(1, "dissent", "Premier", 2_500, ban=1),))
    assert aligned.tariffsummary_verdict == "consistent"


def test_fine_collection_lines_exact() -> None:
    from seasonline.tariff_consistency import fine_collection_lines

    lines = fine_collection_lines((("violent-conduct", 15_000, 15_000, 0),
        ("violent_conduct", 30_000, 10_000, 5_000), ("dissent", 2_500, 0, 0),
        ("spitting", 25_000, 0, 25_000),))
    assert [(row.collection_offence, row.collection_cases,
             row.collection_imposed_cents, row.collection_paid_cents, row.collection_waived_cents,
             row.collection_outstanding_cents, row.collection_collected_basis_points,
             row.collection_verdict) for row in lines] == [
        ("dissent", 1, 2_500, 0, 0, 2_500, 0, "arrears"),
        ("violent_conduct", 2, 45_000, 25_000, 5_000, 15_000, 5_555, "collecting"),
        ("spitting", 1, 25_000, 0, 25_000, 0, 0, "settled")]
    over = fine_collection_lines((("dissent", 2_500, 3_000, 0),))
    assert over[0].collection_verdict == "over_collected"
    assert over[0].collection_outstanding_cents == -500
    with refused("collection_fines_empty", InputError):
        fine_collection_lines(())
    with refused("collection_amount_negative", InputError):
        fine_collection_lines((("dissent", -1, 0, 0),))


def test_division_severity_lines_exact() -> None:
    from seasonline.tariff_consistency import division_severity_lines

    severity_lines = division_severity_lines(CASES)
    assert [(severity_row.severity_division, severity_row.severity_cases,
             severity_row.severity_fines_cents,
             severity_row.severity_ban_matches,
             severity_row.severity_points_deducted,
             severity_row.severity_mean_deviation_basis_points,
             severity_row.severity_index, severity_row.severity_verdict)
            for severity_row in severity_lines] == [
        ("Premier", 3, 42_500, 10, 0, 10_000, 130, "standard"),
        ("Championship", 2, 32_600, 4, 0, 15_200, 70, "standard")]
    severity_heavy = division_severity_lines((
        _case(11, "spitting", "Premier", 25_000, ban=6, points=2),))
    assert (severity_heavy[0].severity_index,
            severity_heavy[0].severity_verdict) == (120, "heavy")
    severity_light = division_severity_lines((
        _case(12, "dissent", "Premier", 2_500),))
    assert (severity_light[0].severity_index,
            severity_light[0].severity_verdict) == (10, "light")


def test_offence_severity_lines_exact() -> None:
    from seasonline.tariff_consistency import offence_severity_lines

    offencesev_lines = offence_severity_lines(CASES)
    assert [(offencesev_row.offencesev_offence,
             offencesev_row.offencesev_cases,
             offencesev_row.offencesev_divisions,
             offencesev_row.offencesev_fines_cents,
             offencesev_row.offencesev_ban_matches,
             offencesev_row.offencesev_points_deducted,
             offencesev_row.offencesev_mean_deviation_basis_points,
             offencesev_row.offencesev_verdict)
            for offencesev_row in offencesev_lines] == [
        ("dissent", 2, ("Championship", "Premier"), 5_100, 2, 0,
         10_200, "steady"),
        ("violent_conduct", 2, ("Championship", "Premier"), 45_000, 6, 0,
         15_000, "escalating"),
        ("spitting", 1, ("Premier",), 25_000, 6, 0, 10_000, "steady")]
