"""Commercial rights inventory board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.rights_inventory import RightFact, rights_board
from tests.factories import assert_refusals

AS_OF = date(2026, 9, 1)


def test_rights_value_split_and_expiry() -> None:
    board = rights_board([
        RightFact("stadium naming", "naming", "sold", 5000000,
                  date(2028, 5, 31)),
        RightFact("shirt front", "shirt", "sold", 3000000,
                  date(2026, 11, 30)),
        RightFact("pitch boards", "boards", "available", 2000000, None),
        RightFact("programme", "media", "withdrawn", 500000, None),
    ], as_of=AS_OF)
    assert board.rights_sold_cents == 8000000
    assert board.rights_available_cents == 2000000
    assert board.rights_sold_share_bp == 8000
    assert board.rights_expiring_soon == 1
    by_name = {line.rights_line_name: line for line in board.rights_lines}
    assert by_name["shirt front"].rights_line_verdict == "expiring_soon"
    assert by_name["pitch boards"].rights_line_verdict == "available"


def test_rights_refusals() -> None:
    assert_refusals([
        ("rights_no_inventory", lambda: rights_board([], as_of=AS_OF)),
        ("rights_status_unknown",
         lambda: rights_board(
             [RightFact("x", "media", "pending", 1, None)], as_of=AS_OF)),
        ("rights_value_negative",
         lambda: rights_board(
             [RightFact("x", "media", "sold", -1, None)], as_of=AS_OF)),
    ], InputError)
