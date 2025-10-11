"""Processor register board."""

from seasonline.errors import InputError
from seasonline.processor_register import ProcessorFact, processor_board
from tests.factories import assert_refusals


def test_processor_compliance_judged() -> None:
    board = processor_board([
        ProcessorFact("registration platform", 500, True, False, False),
        ProcessorFact("photo host", 430, True, True, False),
        ProcessorFact("email sender", 210, False, True, True),
        ProcessorFact("analytics", 500, True, True, True),
    ])
    by_name = {line.processor_line_name: line
               for line in board.processor_lines}
    assert by_name["registration platform"].processor_line_verdict == (
        "compliant")
    assert by_name["photo host"].processor_line_verdict == (
        "transfer_without_safeguard")
    assert by_name["email sender"].processor_line_verdict == "no_contract"
    assert by_name["analytics"].processor_line_verdict == "compliant"
    assert board.processor_noncompliant == 2
    assert board.processor_exposed_records == 640


def test_processor_refusals() -> None:
    assert_refusals([
        ("processor_no_processors", lambda: processor_board([])),
        ("processor_count_negative",
         lambda: processor_board(
             [ProcessorFact("x", -1, True, False, False)])),
    ], InputError)
