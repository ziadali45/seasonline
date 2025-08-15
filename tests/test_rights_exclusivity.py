"""Rights exclusivity board."""

from seasonline.errors import InputError
from seasonline.rights_exclusivity import ExclusivityRight, exclusivity_board
from tests.factories import assert_refusals


def test_exclusivity_conflict_named() -> None:
    board = exclusivity_board([
        ExclusivityRight("banking", "First Bank", True),
        ExclusivityRight("banking", "Second Bank", False),
        ExclusivityRight("airline", "Air Example", True),
        ExclusivityRight("retail", "Shop A", False),
        ExclusivityRight("retail", "Shop B", False),
    ])
    assert board.exclusivity_categories == 3
    assert board.exclusivity_conflicts == (
        "banking: exclusive First Bank beside 1 other(s)",)
    assert board.exclusivity_verdict == "conflicts_present"


def test_exclusivity_clean_and_refusal() -> None:
    board = exclusivity_board([ExclusivityRight("banking", "First", True)])
    assert board.exclusivity_verdict == "clean"
    assert board.exclusivity_conflicts == ()
    assert_refusals([("exclusivity_no_rights",
                      lambda: exclusivity_board([]))], InputError)
