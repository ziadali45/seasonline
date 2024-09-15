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
                           decided_division=division,
                           decided_fine_cents=fine,
                           decided_matches_banned=ban,
                           decided_points_deducted=points)


CASES = (
    _case(1, "violent-conduct", "Premier", 15_000, ban=3),
    _case(2, "violent_conduct", "Championship", 30_000, ban=3),
    _case(3, "dissent", "Premier", 2_500, ban=1),
    _case(4, "dissent", "Championship", 2_600, ban=1),
    _case(5, "spitting", "Premier", 25_000, ban=6),
)


def test_consistency_lines_exact() -> None:
    lines = offence_consistency_lines(CASES)
    assert [(row.consistency_offence, row.consistency_cases,
             row.consistency_divisions, row.consistency_tariff_fine_cents,
             row.consistency_min_fine_cents, row.consistency_max_fine_cents,
             row.consistency_mean_fine_cents,
             row.consistency_fine_spread_basis_points,
             row.consistency_ban_spread, row.consistency_points_spread,
             row.consistency_verdict) for row in lines] == [
        ("violent_conduct", 2, ("Championship", "Premier"), 15_000,
         15_000, 30_000, 22_500, 10_000, 0, 0, "inconsistent"),
        ("dissent", 2, ("Championship", "Premier"), 2_500,
         2_500, 2_600, 2_550, 400, 0, 0, "consistent"),
        ("spitting", 1, ("Premier",), 25_000,
         25_000, 25_000, 25_000, 0, 0, 0, "single_division")]


def test_ban_spread_alone_is_inconsistent() -> None:
    lines = offence_consistency_lines((
        _case(1, "dissent", "Premier", 2_500, ban=1),
        _case(2, "dissent", "Championship", 2_500, ban=2)))
    assert (lines[0].consistency_ban_spread,
            lines[0].consistency_verdict) == (1, "inconsistent")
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
        offence_consistency_lines(
            (_case(9, "dissent", "Premier", 0, points=31),))
    with refused("unknown_offence", InputError):
        offence_consistency_lines((_case(9, "time-wasting", "Premier", 0),))
    with refused("tariff_spread_tolerance", InputError):
        offence_consistency_lines(CASES, spread_tolerance_bp=-1)
