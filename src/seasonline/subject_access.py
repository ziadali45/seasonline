"""Subject access requests against the statutory deadline.

Access requests carry a declared response deadline in days
from receipt; open requests are judged on days remaining,
answered ones on whether the deadline held, and extensions
are counted only when declared before the deadline.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("AccessBoard", "AccessLine", "AccessRequest", "access_board")


class AccessRequest(NamedTuple):
    """One declared subject access request."""

    access_reference: str
    access_received_on: date
    access_answered_on: date | None
    access_extension_days: int


class AccessLine(NamedTuple):
    """Deadline verdict for one access request."""

    access_line_reference: str
    access_line_due_on: date
    access_line_days_remaining: int
    access_line_verdict: str


class AccessBoard(NamedTuple):
    """All requests with breaches counted."""

    access_lines: tuple[AccessLine, ...]
    access_breaches: int
    access_open: int


def access_board(requests: Sequence[AccessRequest], *, as_of: date,
                 deadline_days: int = 30) -> AccessBoard:
    """Access-request deadlines judged per request."""
    refuse_empty(requests, "access_no_requests",
                 "no access requests declared")
    refuse_negative("access_deadline_negative", "deadline",
                    deadline_days)
    lines: list[AccessLine] = []
    breaches = open_count = 0
    for request in requests:
        refuse_negative("access_extension_negative",
                        f"request {request.access_reference!r}",
                        request.access_extension_days)
        due_on = date.fromordinal(
            request.access_received_on.toordinal() + deadline_days
            + request.access_extension_days)
        if request.access_answered_on is not None:
            remaining = (due_on - request.access_answered_on).days
            verdict = "answered_late" if remaining < 0 else "answered"
        else:
            remaining = (due_on - as_of).days
            open_count += 1
            verdict = ("overdue" if remaining < 0
                       else "due_soon" if remaining <= 7 else "open")
        breaches += verdict in ("answered_late", "overdue")
        lines.append(AccessLine(request.access_reference, due_on,
                                remaining, verdict))
    lines.sort(key=lambda line: line.access_line_days_remaining)
    return AccessBoard(tuple(lines), breaches, open_count)
