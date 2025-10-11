"""Scholarship terms board."""

from seasonline.errors import InputError
from seasonline.scholarship_terms import ScholarshipCosts, scholarship_board
from tests.factories import assert_refusals

COSTS = ScholarshipCosts(800000, 600000, 50000, 150000)


def test_scholarship_gap_and_coverage() -> None:
    board = scholarship_board(costs=COSTS, offered_cents=1200000)
    assert board.scholarship_total_cost_cents == 1600000
    assert board.scholarship_gap_cents == 400000
    assert board.scholarship_coverage_bp == 7500
    assert board.scholarship_verdict == "partial_coverage"


def test_scholarship_full_and_unfunded() -> None:
    full = scholarship_board(costs=COSTS, offered_cents=1500000)
    assert full.scholarship_verdict == "full_coverage"
    assert full.scholarship_gap_cents == 100000
    none = scholarship_board(costs=COSTS, offered_cents=0)
    assert none.scholarship_verdict == "unfunded"
    over = scholarship_board(costs=COSTS, offered_cents=1700000)
    assert over.scholarship_verdict == "overfunded"
    assert over.scholarship_gap_cents == 0


def test_scholarship_refusals() -> None:
    assert_refusals([
        ("scholarship_count_negative",
         lambda: scholarship_board(costs=COSTS, offered_cents=-1)),
    ], InputError)
