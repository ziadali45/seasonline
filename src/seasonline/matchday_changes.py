"""Substitution and result-confirmation rules as pure verdicts.

Limits, windows and return rules are judged from plain values: who is
on the pitch, who remains on the bench, who has already come off or
on, and at which minutes earlier changes were made.  A change made at
the half-time minute does not consume a window, and several changes
in the same minute share one window -- the two conventions every
competition using windows actually applies.
"""

from dataclasses import dataclass as _change_dc
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.errors import refuse_input_if as _change_refuse
from seasonline.verdicts import BlockerVerdict

STOPPAGE_ALLOWANCE_MINUTES = 15


@_change_dc(frozen=True, slots=True)
class SubstitutionLimits:
    max_substitutions: int = 5
    max_windows: int = 3
    match_minutes: int = 90
    rolling: bool = False  # substituted players may return


@_change_dc(slots=True, frozen=True)
class ChangeState:
    on_pitch: tuple[int, ...]
    bench: tuple[int, ...]  # named substitutes not yet used
    came_off: tuple[int, ...] = ()
    came_on: tuple[int, ...] = ()
    window_minutes: tuple[int, ...] = ()  # distinct non-half-time minutes
    substitutions_made: int = 0


@_change_dc(frozen=True, slots=True)
class ChangeVerdict(BlockerVerdict):
    substitutions_after: int
    windows_after: tuple[int, ...]
    consumes_window: bool


def validate_change(state: ChangeState, *, off_id: int, on_id: int,
                    minute: int,
                    limits: SubstitutionLimits) -> ChangeVerdict:
    """Every blocker for one proposed substitution, in declaration order."""
    _change_refuse(limits.max_substitutions < 0, "change_limits_invalid",
                   "max_substitutions must not be negative")
    _change_refuse(limits.max_windows < 0, "change_limits_invalid",
                   "max_windows must not be negative")
    _change_refuse(limits.match_minutes < 10, "change_limits_invalid",
                   "match_minutes must be at least ten")
    last_minute = limits.match_minutes + STOPPAGE_ALLOWANCE_MINUTES
    half_time_minute = limits.match_minutes // 2
    change_found: list[str] = []
    if not 1 <= minute <= last_minute:
        change_found.append(f"minute_out_of_range:{minute} not in 1..{last_minute}")
    if off_id == on_id:
        change_found.append(f"same_player:{off_id}")
    if off_id not in state.on_pitch:
        change_found.append(f"player_not_on_pitch:{off_id}")
    returnee = on_id in state.came_off
    if on_id in state.on_pitch:
        change_found.append(f"player_already_on_pitch:{on_id}")
    elif returnee and not limits.rolling:
        change_found.append(f"return_not_allowed:{on_id}")
    elif on_id not in state.bench and not (returnee and limits.rolling):
        change_found.append(f"player_not_on_bench:{on_id}")
    if state.substitutions_made >= limits.max_substitutions:
        change_found.append(
            f"substitution_limit:{state.substitutions_made}"
            f">={limits.max_substitutions}")
    consumes = minute != half_time_minute and minute not in state.window_minutes
    windows_after = state.window_minutes + ((minute,) if consumes else ())
    if consumes and len(windows_after) > limits.max_windows:
        change_found.append(
            f"window_limit:{len(windows_after)}>{limits.max_windows}")
    return ChangeVerdict(state.substitutions_made + 1, windows_after,
                         consumes, blockers=tuple(change_found))


def apply_change(state: ChangeState, *, off_id: int, on_id: int,
                 minute: int, limits: SubstitutionLimits) -> ChangeState:
    """The state after a legal change; illegal changes refuse typed.

    Callers that only need the verdict use ``validate_change``; the
    adapter applies through here so state evolution (pitch, bench,
    came-off/on, windows) is spelled exactly once.
    """
    verdict = validate_change(state, off_id=off_id, on_id=on_id,
                              minute=minute, limits=limits)
    verdict.require_ok("change_not_legal", error=InputError)
    return ChangeState(
        on_pitch=tuple(on_id if pid == off_id else pid
                       for pid in state.on_pitch),
        bench=tuple(pid for pid in state.bench if pid != on_id),
        came_off=(*state.came_off, off_id),
        came_on=(*state.came_on, on_id),
        window_minutes=verdict.windows_after,
        substitutions_made=verdict.substitutions_after)


CONFIRM_WINDOW_DAYS = 7
DISPUTE_WINDOW_DAYS = 14
_RESULT_STATUSES = ("recorded", "verified", "disputed", "void")


@_change_dc(frozen=True, slots=True)
class ConfirmationState:
    status: str  # confirmation state status
    state: str
    confirm_by: date
    dispute_by: date
    can_confirm: bool
    can_dispute: bool
    can_correct: bool
    days_since_recorded: int


def confirmation_state(status: str, recorded_on: date,
                       as_of: date) -> ConfirmationState:
    """Confirm/dispute/correct windows for a result at ``as_of``.

    Confirmation is due within 7 days of recording; dispute and
    correction close 14 days after recording, both bounds inclusive.
    A verified result is confirmed until the dispute window closes,
    then locked; a void result allows nothing.
    """
    if status not in _RESULT_STATUSES:
        raise InputError("unknown_result_status",
                         f"result status {status!r} is not known")
    if as_of < recorded_on:
        raise InputError("confirmation_before_recorded",
                         f"as_of {as_of} is before recorded_on {recorded_on}")
    confirm_by = recorded_on + timedelta(days=CONFIRM_WINDOW_DAYS)
    dispute_by = recorded_on + timedelta(days=DISPUTE_WINDOW_DAYS)
    within_dispute = as_of <= dispute_by
    if status == "recorded":
        state = ("awaiting_confirmation" if as_of <= confirm_by
                 else "confirmation_overdue" if within_dispute else "closed")
        allowed = (within_dispute, within_dispute, within_dispute)
    elif status == "disputed":
        state = "disputed" if within_dispute else "disputed_closed"
        allowed = (True, False, within_dispute)
    elif status == "verified":
        state = "confirmed" if within_dispute else "locked"
        allowed = (False, within_dispute, within_dispute)
    else:
        state, allowed = "void", (False, False, False)
    return ConfirmationState(
        status=status, state=state, confirm_by=confirm_by,
        dispute_by=dispute_by, can_confirm=allowed[0],
        can_dispute=allowed[1], can_correct=allowed[2],
        days_since_recorded=(as_of - recorded_on).days)
