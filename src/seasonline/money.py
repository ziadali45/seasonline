"""Exact money handling: USD integer cents, Decimal parsing at the edge.

Amounts inside the system are always integer cents.  Text typed by an
operator is parsed with :class:`decimal.Decimal` and refused when it carries
a fractional cent -- rounding somebody's money silently is how ledgers drift.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from seasonline.errors import InputError, stripped_text

CENTS_PER_DOLLAR = 100


def parse_cents(text: str, *, field: str = "amount") -> int:
    """Parse a decimal dollar amount into exact integer cents.

    Accepts ``12``, ``12.3``, ``12.34``, ``-5.00``.  Refuses fractional cents
    (``12.345``), thousands separators, currency symbols and empty text.
    """
    cents_text = stripped_text(text)
    if not cents_text:
        raise InputError("amount_blank", f"{field} must not be blank")
    if not re.fullmatch(r"[+-]?\d+(\.\d+)?", cents_text):
        raise InputError("amount_format", f"{field} {text!r} is not a plain decimal amount")
    try:
        value = Decimal(cents_text)
    except InvalidOperation:
        raise InputError("amount_format", f"{field} {text!r} is not a decimal amount") from None
    if not value.is_finite():
        raise InputError("amount_format", f"{field} {text!r} is not a finite amount")
    cents = value * CENTS_PER_DOLLAR
    if cents != cents.to_integral_value():
        raise InputError("amount_fractional_cents",
            f"{field} {text!r} has a fractional cent; amounts are exact cents",
        )
    return int(cents)


def format_cents(cents: int) -> str:
    """Render integer cents as a signed decimal string, e.g. ``-12.34``."""
    sign = "-" if cents < 0 else ""
    whole, part = divmod(abs(cents), CENTS_PER_DOLLAR)
    return f"{sign}{whole}.{part:02d}"


def split_cents(total_cents: int, parts: int) -> list[int]:
    """Split ``total_cents`` into ``parts`` shares summing exactly to the total.

    The remainder is distributed one cent at a time to the earliest shares,
    so no cent is created or destroyed (instalment plans rely on this).
    """
    if parts <= 0:
        raise InputError("split_parts", "parts must be a positive integer")
    return allocate_cents(total_cents, [1] * parts)


def basis_points_of(numerator: int, denominator: int) -> int:
    """Exact rate in basis points, floored; zero denominator is 0.

    Callers also return the raw counts, so the rate is never read
    alone and a zero denominator cannot masquerade as a real zero.
    """
    return numerator * 10000 // denominator if denominator else 0


def per_hundred_bp(numerator: int, units: int) -> int:
    """Rate per hundred units in basis points (players per coach).

    ``basis_points_of(n, units * 100)`` was re-spelled at ratio
    boards; naming it keeps the per-hundred reading explicit and
    the zero-units case at the shared zero.
    """
    return basis_points_of(numerator, units * 100)


def percent_cents(amount_cents: int, basis_points: int) -> int:
    """Return ``basis_points`` of ``amount_cents``, floored toward zero.

    Basis points keep percentages exact integers (250 = 2.50%); the caller
    decides where the floored remainder belongs and must account for it.
    """
    if basis_points < 0:
        raise InputError("percent_negative", "basis points must not be negative")
    product = amount_cents * basis_points
    quotient = abs(product) // 10_000
    return quotient if product >= 0 else -quotient


def allocate_cents(total_cents: int, weights: list[int]) -> list[int]:
    """Allocate ``total_cents`` proportionally to ``weights``, exactly.

    Largest-remainder method: every share is floored, then leftover cents go
    to the largest fractional remainders (earliest index wins ties), so the
    shares always sum to the total.
    """
    if not weights:
        raise InputError("allocate_weights", "at least one weight is required")
    if any(weight < 0 for weight in weights):
        raise InputError("allocate_weights", "weights must not be negative")
    weight_sum = sum(weights)
    if weight_sum == 0:
        raise InputError("allocate_weights", "weights must not all be zero")
    if total_cents < 0:
        return [-share for share in allocate_cents(-total_cents, weights)]
    floors: list[int] = []
    remainders: list[int] = []
    for weight in weights:
        numerator = total_cents * weight
        floors.append(numerator // weight_sum)
        remainders.append(numerator % weight_sum)
    leftover = total_cents - sum(floors)
    order = sorted(range(len(weights)), key=lambda i: (-remainders[i], i))
    for index in order[:leftover]:
        floors[index] += 1
    return floors


def stored_balance_cents(invoice: Mapping[str, object]) -> int:
    """An invoice row's derived balance; a draft's NULL balance is zero owed.

    One home for reading the derived column so allocation, refund and
    planning views agree that an unissued invoice owes nothing yet --
    issued invoices always carry the recomputed integer.
    """
    value = invoice.get("balance_cents")
    return value if type(value) is int else 0
