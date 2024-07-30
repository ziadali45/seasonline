"""Transfer window calendar, deadline extensions, free agents.

Pure functions over explicit dates.  A window is open on both its
opening and closing dates; after it closes, only two doors remain
-- a deal sheet lodged before the deadline earns a short extension
to complete paperwork, and a player released before the window
closed may register as a free agent.  Both exceptions are judged
from the dates that qualify them, never from when the operator
happens to ask.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _window_bad


class TransferWindow(NamedTuple):
    """One registration window, inclusive at both ends."""

    transfer_window_name: str
    window_opens_on: date
    window_closes_on: date


class WindowLine(NamedTuple):
    """One window's state at the reading date."""

    window_line_name: str
    window_line_status: str
    window_line_days_remaining: int
    window_line_days_until_open: int


class WindowCalendar(NamedTuple):
    """Every window judged at one date, with the next opening named."""

    calendar_lines: tuple[WindowLine, ...]
    calendar_open_name: str | None
    calendar_next_opening: date | None
    calendar_days_to_next_opening: int | None


def _checked_windows(windows: Sequence[TransferWindow],
                     ) -> tuple[TransferWindow, ...]:
    """Windows in opening order, refusing overlaps and bad spans."""
    _window_bad(not windows, "window_calendar_empty",
                "at least one transfer window is required")
    _window_bad(any(not checked_window.transfer_window_name.strip() for checked_window in windows),
                "window_name", "transfer window name must be non-blank")
    _window_bad(any(checked_window.window_closes_on < checked_window.window_opens_on
                    for checked_window in windows),
                "window_span", "transfer window closes before it opens")
    names = [checked_window.transfer_window_name
             for checked_window in windows]
    _window_bad(len(set(names)) != len(names), "window_duplicate",
                "a transfer window is named twice")
    ordered = tuple(sorted(windows, key=lambda window: window.window_opens_on))
    _window_bad(any(ordered[index].window_opens_on
                    <= ordered[index - 1].window_closes_on
                    for index in range(1, len(ordered))),
                "window_overlap", "transfer windows must not overlap")
    return ordered


def window_calendar(windows: Sequence[TransferWindow], *,
                    as_of: date) -> WindowCalendar:
    """Judge each window open, upcoming or closed at ``as_of``.

    Days remaining counts the closing date itself, so deadline day
    reads one day remaining, not zero -- the window is still open
    for business that day.  The next opening is the first window
    opening after ``as_of``; inside a window it names the window
    after the open one, which is when planning resumes.
    """
    lines: list[WindowLine] = []
    open_name: str | None = None
    next_opening: date | None = None
    for window in _checked_windows(windows):
        status, remaining, until_open = "closed", 0, 0
        if window.window_opens_on <= as_of <= window.window_closes_on:
            status, open_name = "open", window.transfer_window_name
            remaining = (window.window_closes_on - as_of).days + 1
        elif as_of < window.window_opens_on:
            status = "upcoming"
            until_open = (window.window_opens_on - as_of).days
            if next_opening is None:
                next_opening = window.window_opens_on
        lines.append(WindowLine(
            window_line_name=window.transfer_window_name, window_line_status=status,
            window_line_days_remaining=remaining,
            window_line_days_until_open=until_open))
    return WindowCalendar(
        calendar_lines=tuple(lines), calendar_open_name=open_name,
        calendar_next_opening=next_opening,
        calendar_days_to_next_opening=(
            (next_opening - as_of).days if next_opening else None))


class DeadlineVerdict(NamedTuple):
    """Deadline-day completion verdict for one deal."""

    deadline_status: str
    deadline_effective_close: date
    deadline_days_late: int


def deadline_extension(window: TransferWindow, *, submitted_on: date,
                       deal_sheet_on: date | None = None,
                       extension_days: int = 2) -> DeadlineVerdict:
    """Judge a submission against the close and its extension.

    Inside the window is ``in_window``.  After the close, a deal
    sheet lodged on or before deadline day earns ``extension_days``
    to complete: submissions inside that span are
    ``extension_granted``, later ones ``late`` with the exact days
    past the effective close.  No deal sheet, no extension -- the
    effective close is the window close itself.
    """
    _window_bad(not 0 <= extension_days <= 14, "window_extension_days",
                "deadline extension must lie in 0..14 days")
    _window_bad(submitted_on < window.window_opens_on,
                "window_submitted_before_open",
                "a deal cannot be submitted before the window opens")
    _window_bad(deal_sheet_on is not None
                and deal_sheet_on < window.window_opens_on,
                "window_deal_sheet_before_open",
                "a deal sheet cannot predate the window it completes")
    sheet_in_time = (deal_sheet_on is not None
                     and deal_sheet_on <= window.window_closes_on)
    effective_close = (window.window_closes_on + timedelta(days=extension_days)
                       if sheet_in_time else window.window_closes_on)
    status = "late"
    if submitted_on <= window.window_closes_on:
        status = "in_window"
    elif submitted_on <= effective_close:
        status = "extension_granted"
    return DeadlineVerdict(
        deadline_status=status, deadline_effective_close=effective_close,
        deadline_days_late=max((submitted_on - effective_close).days, 0))


class FreeAgentVerdict(NamedTuple):
    """Free-agent exception verdict, blockers in rule order."""

    free_agent_eligible: bool
    free_agent_blockers: tuple[str, ...]
    free_agent_days_since_release: int


def free_agent_eligibility(*, released_on: date | None,
                           window_closes_on: date, as_of: date,
                           registered_elsewhere: bool = False,
                           ) -> FreeAgentVerdict:
    """Judge the free-agent exception after a window closes.

    The exception covers a player released on or before the window
    close who has not registered elsewhere since; a player still
    under contract, released after the close, or already signed
    must wait for the next window.  Inside the window the verdict
    is eligible without the exception, so blockers stay empty.
    """
    _window_bad(released_on is not None and released_on > as_of,
                "free_agent_release_future", "release date is after the reading date")
    free_blockers: list[str] = []
    if as_of > window_closes_on:
        if released_on is None:
            free_blockers.append("still_under_contract")
        elif released_on > window_closes_on:
            free_blockers.append(f"released_after_close:{released_on.isoformat()}")
        if registered_elsewhere:
            free_blockers.append("registered_elsewhere")
    return FreeAgentVerdict(
        free_agent_eligible=not free_blockers,
        free_agent_blockers=tuple(free_blockers),
        free_agent_days_since_release=(
            (as_of - released_on).days if released_on else 0))
