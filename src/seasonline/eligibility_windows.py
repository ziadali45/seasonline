"""Pure eligibility windows: registration phases, transfers, deadlines.

Companion to ``eligibility_rules`` for the time-boxed side of eligibility:
when a player may register or move, what a late registration costs in exact
cents, and how close a squad deadline is.  Window dates are inclusive at
both ends unless a docstring says otherwise; no clock is ever read.
"""


from dataclasses import dataclass as _dataclass
from datetime import date

from seasonline.errors import require_input as _require


@_dataclass(frozen=True, order=False, slots=True)
class WindowQuote:
    phase: str
    fee_cents: int | None
    days_until_open: int
    days_late: int
    days_until_close: int


@_dataclass(slots=True, frozen=True, order=False)
class TransferRequest:
    from_team: str
    to_team: str
    cup_appearances_for_other: int
    transfers_this_season: int
    has_clearance_certificate: bool


@_dataclass(slots=True, order=False, frozen=True)
class TransferVerdict:
    eligible: bool  # league eligibility; cup_tied is separate
    phase: str  # window phase on the decision date
    cup_tied: bool
    reasons: tuple[str, ...]


@_dataclass(order=False, frozen=True, slots=True)
class DeadlineStatus:
    status: str  # deadline status status
    days_remaining: int
    deadline: date
    as_of: date


def registration_quote(opens: date, closes: date, grace_days: int,
                       base_fee_cents: int, on: date) -> WindowQuote:
    """Phase and fee on ``on``; ``opens`` and ``closes`` are both open days.

    Grace runs ``grace_days`` days after ``closes`` with a surcharge of 25% of
    base for 1-3 days late, 50% for 4-7, 100% beyond, rounded up to a cent.
    ``days_until_close`` goes negative once the ordinary window has shut.
    """
    _require(opens <= closes, "invalid_registration_window", f"{opens}..{closes}")
    _require(0 <= grace_days <= 30, "invalid_grace_days", f"{grace_days}")
    _require(base_fee_cents >= 0, "invalid_base_fee", f"{base_fee_cents}")
    until_close = (closes - on).days
    if on < opens:
        return WindowQuote("before", base_fee_cents, (opens - on).days, 0, until_close)
    if on <= closes:
        return WindowQuote("open", base_fee_cents, 0, 0, until_close)
    late = -until_close
    if late > grace_days:
        return WindowQuote("closed", None, 0, late, until_close)
    percent = 25 if late <= 3 else 50 if late <= 7 else 100
    return WindowQuote("grace", base_fee_cents - (-base_fee_cents * percent // 100),
                       0, late, until_close)


def transfer_verdict(request: TransferRequest, opens: date, closes: date,
                     on: date) -> TransferVerdict:
    """Decide a move: window phase, one transfer per season, certificate.

    Window dates are inclusive with no grace.  A free agent (empty
    ``from_team``) needs no clearance certificate; a contracted player does.
    Cup appearances for another club make the player cup-tied but never
    block the league transfer itself.
    """
    _require(opens <= closes, "invalid_transfer_window", f"{opens}..{closes}")
    _require(bool(request.to_team.strip()), "invalid_destination_team", "blank destination")
    _require(request.cup_appearances_for_other >= 0, "invalid_cup_appearances",
           f"{request.cup_appearances_for_other}")
    _require(request.transfers_this_season >= 0, "invalid_transfer_count",
           f"{request.transfers_this_season}")
    phase = "before" if on < opens else "open" if on <= closes else "closed"
    origin = request.from_team.strip()
    reasons = [f"window_{phase}"] if phase != "open" else []
    same = origin and origin.casefold() == request.to_team.strip().casefold()
    reasons += ["same_team"] if same else []
    reasons += ["transfer_limit_reached"] if request.transfers_this_season >= 1 else []
    uncertified = origin and not request.has_clearance_certificate
    reasons += ["clearance_certificate_missing"] if uncertified else []
    return TransferVerdict(not reasons, phase,
                           request.cup_appearances_for_other > 0, tuple(reasons))


def deadline_status(deadline: date, as_of: date, warn_days: int = 7) -> DeadlineStatus:
    """Countdown: overdue, due today, closing soon, or open.

    ``closing_soon`` covers 1..``warn_days`` days remaining inclusive, so a
    deadline exactly ``warn_days`` away already warns.
    """
    _require(0 <= warn_days <= 60, "invalid_warn_days", f"{warn_days}")
    remaining = (deadline - as_of).days
    status = ("overdue" if remaining < 0 else "due_today" if remaining == 0
              else "closing_soon" if remaining <= warn_days else "open")
    return DeadlineStatus(status, remaining, deadline, as_of)
