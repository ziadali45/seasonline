"""Substitution rules as pure verdicts over the current match state.

Limits, windows and return rules are judged from plain values: who is
on the pitch, who remains on the bench, who has already come off or
on, and at which minutes earlier changes were made.  A change made at
the half-time minute does not consume a window, and several changes
in the same minute share one window -- the two conventions every
competition using windows actually applies.
"""

from dataclasses import dataclass as _change_dc

from seasonline.errors import refuse_input_if as _change_refuse
from seasonline.matchday_sheets import BlockerVerdict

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
    blockers: tuple[str, ...]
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
    found: list[str] = []
    if not 1 <= minute <= last_minute:
        found.append(f"minute_out_of_range:{minute} not in 1..{last_minute}")
    if off_id == on_id:
        found.append(f"same_player:{off_id}")
    if off_id not in state.on_pitch:
        found.append(f"player_not_on_pitch:{off_id}")
    returnee = on_id in state.came_off
    if on_id in state.on_pitch:
        found.append(f"player_already_on_pitch:{on_id}")
    elif returnee and not limits.rolling:
        found.append(f"return_not_allowed:{on_id}")
    elif on_id not in state.bench and not (returnee and limits.rolling):
        found.append(f"player_not_on_bench:{on_id}")
    if state.substitutions_made >= limits.max_substitutions:
        found.append(
            f"substitution_limit:{state.substitutions_made}"
            f">={limits.max_substitutions}")
    consumes = minute != half_time_minute and minute not in state.window_minutes
    windows_after = state.window_minutes + ((minute,) if consumes else ())
    if consumes and len(windows_after) > limits.max_windows:
        found.append(
            f"window_limit:{len(windows_after)}>{limits.max_windows}")
    return ChangeVerdict(tuple(found), state.substitutions_made + 1,
                         windows_after, consumes)


def apply_change(state: ChangeState, *, off_id: int, on_id: int,
                 minute: int, limits: SubstitutionLimits) -> ChangeState:
    """The state after a legal change; illegal changes refuse typed.

    Callers that only need the verdict use ``validate_change``; the
    adapter applies through here so state evolution (pitch, bench,
    came-off/on, windows) is spelled exactly once.
    """
    verdict = validate_change(state, off_id=off_id, on_id=on_id,
                              minute=minute, limits=limits)
    _change_refuse(not verdict.ok, "change_not_legal",
                   "; ".join(verdict.blockers))
    return ChangeState(
        on_pitch=tuple(on_id if pid == off_id else pid
                       for pid in state.on_pitch),
        bench=tuple(pid for pid in state.bench if pid != on_id),
        came_off=(*state.came_off, off_id),
        came_on=(*state.came_on, on_id),
        window_minutes=verdict.windows_after,
        substitutions_made=verdict.substitutions_after)
