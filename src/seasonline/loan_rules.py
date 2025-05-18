"""Loan limits, emergency loans and recall activation.

Pure functions over caller-supplied loan rows.  A club may borrow
and lend only so many players at once, and only so many from its
own division, so a title race cannot be stocked from rivals.
Emergency loans exist for one crisis -- no fit goalkeeper -- and
recall clauses bite only inside their windows.  Every cap is
judged exactly; a club one over hears the number, not a clamp.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.board_shapes import verdict_count
from seasonline.errors import refuse_input_if as _loan_bad


class LoanEntry(NamedTuple):
    """One active loan touching the judged club."""

    loan_player: str
    loan_direction: str
    loan_counterpart: str
    loan_same_division: bool = False


class LoanLimitBoard(NamedTuple):
    """Loan counts against in, out and same-division caps."""

    loan_in_count: int
    loan_out_count: int
    loan_same_division_in: int
    loan_blockers: tuple[str, ...]
    loan_verdict: str


def loan_limit_board(entries: Sequence[LoanEntry], *, club: str,
                     max_in: int = 4, max_out: int = 8,
                     max_same_division_in: int = 2) -> LoanLimitBoard:
    """Judge a club's active loans against the three caps.

    Direction is from the judged club's side: ``in`` borrows,
    ``out`` lends.  The same-division cap counts only borrowed
    players from division rivals, the stockpiling the rule exists
    to stop; lending to a rival is the parent club's choice.
    """
    _loan_bad(not club.strip(), "loan_club_name", "club name must be non-blank")
    _loan_bad(not 0 <= max_in <= 20, "loan_max_in", "loan-in cap in 0..20")
    _loan_bad(not 0 <= max_out <= 30, "loan_max_out", "loan-out cap in 0..30")
    _loan_bad(not 0 <= max_same_division_in <= max_in,
              "loan_max_same_division",
              "same-division cap must lie within the loan-in cap")
    _loan_bad(any(not entry.loan_player.strip()
                  or not entry.loan_counterpart.strip() for entry in entries),
              "loan_entry_names", "loan player and counterpart must be non-blank")
    _loan_bad(any(entry.loan_direction not in ("in", "out") for entry in entries),
              "loan_direction", "loan direction must be in or out")
    _loan_bad(any(entry.loan_counterpart == club for entry in entries),
              "loan_counterpart_self", "a club cannot loan with itself")
    loan_players = [entry.loan_player for entry in entries]
    _loan_bad(len(set(loan_players)) != len(loan_players), "loan_player_duplicate",
              "a player is on one loan at a time")
    in_count = verdict_count(entries, "loan_direction", "in")
    out_count = len(entries) - in_count
    same_in = sum(1 for entry in entries
                  if entry.loan_direction == "in" and entry.loan_same_division)
    loan_blockers: list[str] = []
    if in_count > max_in:
        loan_blockers.append(f"loans_in_over_cap:{in_count}/{max_in}")
    if out_count > max_out:
        loan_blockers.append(f"loans_out_over_cap:{out_count}/{max_out}")
    if same_in > max_same_division_in:
        loan_blockers.append(
            f"same_division_over_cap:{same_in}/{max_same_division_in}")
    return LoanLimitBoard(
        loan_in_count=in_count, loan_out_count=out_count,
        loan_same_division_in=same_in, loan_blockers=tuple(loan_blockers),
        loan_verdict="blocked" if loan_blockers else "within_limits")


class EmergencyVerdict(NamedTuple):
    """Emergency-loan verdict with the crisis numbers beside it."""

    emergency_eligible: bool
    emergency_blockers: tuple[str, ...]
    emergency_fit_goalkeepers: int


def emergency_loan_verdict(*, registered_goalkeepers: int,
                           unavailable_goalkeepers: int,
                           window_open: bool) -> EmergencyVerdict:
    """Judge an emergency goalkeeper loan outside the window.

    The exception needs a genuine crisis: fewer than two fit
    registered goalkeepers.  Inside an open window it never
    applies -- sign normally -- so an open window is itself a
    blocker, keeping the exception from becoming a shortcut.
    """
    _loan_bad(not 0 <= registered_goalkeepers <= 10, "loan_goalkeepers",
              "registered goalkeepers must lie in 0..10")
    _loan_bad(not 0 <= unavailable_goalkeepers <= registered_goalkeepers,
              "loan_goalkeepers_unavailable",
              "unavailable goalkeepers cannot exceed registered")
    fit = registered_goalkeepers - unavailable_goalkeepers
    emergency_blockers: list[str] = []
    if window_open:
        emergency_blockers.append("window_open_sign_normally")
    if fit >= 2:
        emergency_blockers.append(f"fit_goalkeepers:{fit}/2")
    return EmergencyVerdict(
        emergency_eligible=not emergency_blockers,
        emergency_blockers=tuple(emergency_blockers),
        emergency_fit_goalkeepers=fit)


class RecallVerdict(NamedTuple):
    """Recall activation verdict at a reading date."""

    recall_status: str
    recall_window_closes_on: date | None
    recall_days_left: int


def recall_activation(windows: Sequence[tuple[date, date]], *,
                      as_of: date, appearances: int,
                      min_appearances: int = 0) -> RecallVerdict:
    """Judge whether a recall clause can bite at ``as_of``.

    Recall is ``active`` only inside a declared window and once
    the loanee has made ``min_appearances`` -- a clause that also
    protects the borrowing club's planning.  Outside a window the
    verdict is ``outside_window``; inside but short of appearances
    it is ``appearances_short``, with days left in the window.
    """
    _loan_bad(not windows, "recall_windows_empty",
              "at least one recall window is required")
    _loan_bad(any(open_on > close_on for open_on, close_on in windows),
              "recall_window_span", "recall window opens after it closes")
    _loan_bad(appearances < 0, "recall_appearances",
              "appearances must not be negative")
    _loan_bad(not 0 <= min_appearances <= 60, "recall_min_appearances",
              "minimum appearances must lie in 0..60")
    for open_on, close_on in windows:
        if open_on <= as_of <= close_on:
            status = ("active" if appearances >= min_appearances
                      else "appearances_short")
            return RecallVerdict(recall_status=status,
                                 recall_window_closes_on=close_on,
                                 recall_days_left=(close_on - as_of).days)
    return RecallVerdict(recall_status="outside_window",
                         recall_window_closes_on=None, recall_days_left=0)
