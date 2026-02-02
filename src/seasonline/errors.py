"""Typed errors with stable codes.

Every refusal an operator can trigger is a :class:`SeasonlineError` carrying a
stable machine-readable ``code`` and the process exit code the CLI should use:
``1`` for a negative or partial outcome, ``2`` for unusable input.  Nothing in
the domain raises bare ``ValueError``/``KeyError`` for operator input, and
nothing silently clamps, zeroes or corrects a bad value.
"""

from __future__ import annotations

from collections.abc import Mapping


class SeasonlineError(Exception):
    """Base class for all operator-visible refusals."""

    exit_code = 1

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class InputError(SeasonlineError):
    """The input itself is unusable (bad shape, unknown field, bad date)."""

    exit_code = 2


class RefusalError(SeasonlineError):
    """Well-formed input refused by a domain rule (conflict, state, quota)."""

    exit_code = 1


class StorageError(SeasonlineError):
    """The database or filesystem could not honour a well-formed request."""

    exit_code = 1


def refusal(code: str, message: str) -> RefusalError:
    return RefusalError(code, message)


def require(condition: bool, code: str, message: str) -> None:
    """Raise a typed refusal unless ``condition`` holds."""
    if not condition:
        raise RefusalError(code, message)


def require_status(
    row: Mapping[str, object], allowed: tuple[str, ...], code: str, label: str) -> None:
    """Refuse unless ``row`` is in one of ``allowed`` statuses.

    The one spelling for the domain state guards; the message always names
    the actual status so operators see why the verb refused.
    """
    if row["status"] not in allowed:
        raise RefusalError(code, f"{label} is {row['status']}")


def refuse_status(
    row: Mapping[str, object], forbidden: tuple[str, ...], code: str,
    label: str, detail: str = "") -> None:
    """Refuse when ``row`` is in one of ``forbidden`` statuses.

    The inverse spelling of :func:`require_status` for guards that name
    the closed states (void, written-off, reversed) rather than every
    open one; the message names the actual status either way, so the
    two spellings read identically to operators.
    """
    if row["status"] in forbidden:
        raise RefusalError(code, f"{label} is {row['status']}{detail}")


def require_positive(value: int, code: str, message: str) -> int:
    """Return ``value`` when positive, else a typed input refusal.

    Money and quantity arguments share this guard so a zero or negative
    amount can never be silently clamped to a no-op anywhere.
    """
    if value <= 0:
        raise InputError(code, message)
    return value


def require_input(condition: bool, code: str, message: str) -> None:
    """Raise a typed input error unless ``condition`` holds."""
    if not condition:
        raise InputError(code, message)


def refuse_input_if(bad: bool, code: str, message: str) -> None:
    """Raise a typed input error when ``bad`` holds.

    The planning engines phrase guards as the defect they refuse
    (``refuse_input_if(blank, ...)``); one home keeps that spelling from
    being re-declared per engine module.
    """
    require_input(not bad, code, message)


def refuse_empty(values: object, code: str, message: str) -> None:
    """Refuse an empty declared collection with a stable code.

    Planning engines each re-spelled ``_bad(not xs, code, msg)``;
    one home keeps the empty-input shape identical while each
    engine keeps its own code and wording.
    """
    if not values:
        raise InputError(code, message)


def refuse_negative(code: str, label: str, *values: int) -> None:
    """Refuse when any declared count is negative, naming the owner.

    Planning engines each re-spelled ``min(...) < 0`` guards with
    their own code; one home keeps the shape (and the message)
    identical while each engine keeps its stable code.
    """
    if values and min(values) < 0:
        raise InputError(code, f"{label} carries a negative count")


def refuse_range(value: int, low: int, high: int, code: str,
                 label: str, unit: str = "") -> None:
    """Refuse a declared parameter outside its inclusive range.

    Planning engines each re-spelled ``_bad(not lo <= v <= hi, code,
    "label must lie in lo..hi")``; one home keeps the comparison and
    the message identical while each engine keeps its stable code,
    label and unit wording.
    """
    if not low <= value <= high:
        raise InputError(code, f"{label} must lie in {low}..{high}{unit}")


def is_blank(value: object) -> bool:
    """True unless ``value`` is a string with non-space content."""
    return not isinstance(value, str) or not value.strip()


def is_int_at_least(value: object, minimum: int) -> bool:
    """True for a real ``int`` (never ``bool``) at or above ``minimum``."""
    return type(value) is int and value >= minimum


def stripped_text(text: str) -> str:
    """Operator text without surrounding whitespace.

    Every parser (dates, times, money) trims the same way before
    judging shape, so a padded value is accepted or refused
    identically at each boundary.
    """
    return text.strip()


def require_reason(reason: str | None, code: str = "reason_required") -> str:
    """Return a stripped non-blank reason or refuse.

    Destructive and disciplinary verbs all demand a recorded reason; one home
    for the rule keeps the wording and code identical everywhere.
    """
    text = (reason or "").strip()
    if not text:
        raise InputError(code, "a non-blank --reason is required")
    return text


def require_actor(actor: str | None) -> str:
    """Return a stripped non-blank actor or refuse (audit attribution)."""
    text = (actor or "").strip()
    if not text:
        raise InputError("actor_required", "a non-blank --actor is required")
    return text


def collect_blockers(checks: tuple[tuple[bool, str], ...]) -> list[str]:
    """Messages of every failed check, in declaration order.

    Guard functions declare their rules as (failed, message) rows instead
    of repeating append shapes; blockers accumulate, never fail fast.
    """
    return [message for failed, message in checks if failed]
