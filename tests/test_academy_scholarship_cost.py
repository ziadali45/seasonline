"""Academy scholarship cost board."""

from seasonline.academy_scholarship_cost import (
    ScholarshipPackage,
    scholarship_board,
)
from tests.factories import refusal_batch


def test_scholarship_cost_against_budget() -> None:
    board = scholarship_board((
        ScholarshipPackage("Alex", 200000, 150000, 50000),
        ScholarshipPackage("Ben", 200000, 0, 50000),
        ScholarshipPackage("Cal", 200000, 150000, 50000),
    ), budget_cents=1000000)
    assert board.scholar_players == 3
    assert board.scholar_total_cents == 1050000
    assert board.scholar_budget_used_bp == 10500
    assert board.scholar_overrun_cents == 50000
    assert board.scholar_verdict == "over_budget"


def test_scholarship_within_and_refusals() -> None:
    board = scholarship_board(
        [ScholarshipPackage("Alex", 100000, 0, 0)], budget_cents=200000)
    assert board.scholar_verdict == "within_budget"
    assert board.scholar_budget_used_bp == 5000
    with refusal_batch("scholarship_within_and_refusals") as batch:
        batch.case("scholarship_no_packages",
         lambda: scholarship_board([], budget_cents=1))
        batch.case("scholarship_cost_negative",
         lambda: scholarship_board(
             [ScholarshipPackage("Alex", -1, 0, 0)], budget_cents=1))
