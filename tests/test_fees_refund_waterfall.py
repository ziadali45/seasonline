"""Pure refund waterfall: order, exact slices, blockers, property."""

import random

from seasonline.errors import InputError
from seasonline.fees_refund_waterfall import RefundSource, refund_waterfall
from tests.factories import assert_refusals

SOURCES = (
    RefundSource("alloc-old", 1, 10, "allocated", 4000, "2026-08-01"),
    RefundSource("unalloc-new", 2, None, "unallocated", 1500, "2026-09-01"),
    RefundSource("alloc-new", 2, 11, "allocated", 3000, "2026-09-01"),
    RefundSource("unalloc-old", 1, None, "unallocated", 500, "2026-08-01"),
)


def test_refund_waterfall_exact_order_and_slices() -> None:
    verdict = refund_waterfall(6000, SOURCES)
    assert verdict.ok and verdict.available_cents == 9000
    assert [(s.source_id, s.amount_cents, s.remaining_cents)
            for s in verdict.slices] == [
        ("unalloc-old", 500, 0), ("unalloc-new", 1500, 0),
        ("alloc-new", 3000, 0), ("alloc-old", 1000, 3000)]


def test_refund_waterfall_blockers() -> None:
    over = refund_waterfall(9001, SOURCES)
    assert over.blockers == ("refund_exceeds_available:9001>9000",)
    assert over.slices == ()
    assert refund_waterfall(1, ()).blockers == (
        "no_refund_sources", "refund_exceeds_available:1>0")


def test_refund_waterfall_input_refusals() -> None:
    assert_refusals([("refund_amount", lambda: refund_waterfall(0, SOURCES)),
        ("refund_kind", lambda: refund_waterfall(1, (
            RefundSource("x", 1, None, "cash", 100, "2026-08-01"),))),
        ("refund_source", lambda: refund_waterfall(1, SOURCES + SOURCES[:1])),
        ("refund_available", lambda: refund_waterfall(1, (
            RefundSource("x", 1, None, "unallocated", -1, "2026-08-01"),)))],
        InputError)


def test_refund_waterfall_property_slices_sum_to_amount() -> None:
    rng = random.Random(20261228)
    for _refund_trial in range(60):
        sources = tuple(RefundSource(
            f"s{n}", n + 1, None if n % 2 else n + 10,
            "unallocated" if n % 2 else "allocated",
            rng.randint(0, 50000), f"2026-0{rng.randint(1, 9)}-15")
            for n in range(rng.randint(1, 6)))
        available = sum(s.available_cents for s in sources)
        if not available:
            continue
        amount = rng.randint(1, available)
        verdict = refund_waterfall(amount, sources)
        assert verdict.ok
        assert sum(s.amount_cents for s in verdict.slices) == amount
        assert all(s.remaining_cents >= 0 for s in verdict.slices)
