"""Pure write-off verdict: exact remaining, blockers, separation."""

import random

from seasonline.errors import InputError
from seasonline.fees_writeoff import assess_write_off
from tests.factories import assert_refusals

BASE = {"invoice_status": "overdue", "balance_cents": 10000,
        "amount_cents": 4000, "reason": "hardship",
        "requested_by": "treasurer", "requested_on": "2026-09-10"}


def test_partial_write_off_exact_remaining() -> None:
    verdict = assess_write_off(**BASE)
    assert (verdict.ok, verdict.remaining_cents, verdict.full) == (True, 6000, False)
    full = assess_write_off(**{**BASE, "amount_cents": 10000})
    assert (full.ok, full.remaining_cents, full.full) == (True, 0, True)


def test_write_off_blockers_accumulate() -> None:
    verdict = assess_write_off(
        **{**BASE, "invoice_status": "paid", "amount_cents": 12000,
           "open_requests": 2, "decided_by": "treasurer",
           "decided_on": "2026-09-09"})
    assert verdict.blockers == (
        "invoice_not_open:paid", "amount_exceeds_balance:12000>10000",
        "open_request_exists:2", "approver_same_as_requester",
        "decision_before_request:2026-09-09<2026-09-10")
    assert verdict.require_ok.__self__ is verdict
    zero = assess_write_off(**{**BASE, "balance_cents": 0, "amount_cents": 1})
    assert zero.blockers == ("balance_not_positive",
                             "amount_exceeds_balance:1>0")


def test_write_off_input_refusals() -> None:
    assert_refusals([("write_off_amount",
                      lambda: assess_write_off(**{**BASE, "amount_cents": 0})),
        ("write_off_balance",
         lambda: assess_write_off(**{**BASE, "balance_cents": -1})),
        ("write_off_reason",
         lambda: assess_write_off(**{**BASE, "reason": "  "})),
        ("write_off_requester",
         lambda: assess_write_off(**{**BASE, "requested_by": ""})),
        ("date_format",
         lambda: assess_write_off(**{**BASE, "requested_on": "10/09/2026"}))],
        InputError)


def test_write_off_property_remaining_sums_to_balance() -> None:
    rng = random.Random(20261226)
    for _trial in range(80):
        balance = rng.randint(1, 500000)
        amount = rng.randint(1, balance)
        verdict = assess_write_off(**{**BASE, "balance_cents": balance,
                                      "amount_cents": amount})
        assert verdict.ok and verdict.remaining_cents + amount == balance
        assert verdict.full is (amount == balance)
