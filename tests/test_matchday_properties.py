"""Seeded property checks over the pure matchday verdicts.

Deterministic pseudo-random sequences (fixed seeds, no hypothesis):
legal substitution sequences preserve squad invariants, confirmation
windows only close as time passes, and sheet shape verdicts agree with
an independent recount of the named players.
"""

import itertools
import random
from datetime import date, timedelta

from seasonline import matchday_sheets
from seasonline.matchday_changes import (
    ChangeState,
    SubstitutionLimits,
    apply_change,
    confirmation_state,
    validate_change,
)


def test_random_legal_substitutions_preserve_squad() -> None:
    rng = random.Random(20260905)
    for trial in range(60):
        starters = tuple(range(1, 12))
        bench = tuple(range(12, 19))
        state = ChangeState(on_pitch=starters, bench=bench)
        window_rules = SubstitutionLimits(
            max_substitutions=rng.choice((3, 5, 5, 7)),
            max_windows=rng.choice((2, 3, 3, 4)),
            match_minutes=rng.choice((80, 90, 90, 100)))
        minute = 1
        for _step in range(12):
            minute = min(minute + rng.choice((0, 0, 5, 11, 23)),
                         window_rules.match_minutes + 15)
            off = rng.choice(state.on_pitch)
            on = rng.choice(state.bench) if state.bench else None
            if on is None:
                break
            verdict = validate_change(state, off_id=off, on_id=on,
                                      minute=minute, limits=window_rules)
            if verdict.ok:
                state = apply_change(state, off_id=off, on_id=on,
                                     minute=minute, limits=window_rules)
            else:
                continue
            assert len(state.on_pitch) == 11, trial
            assert len(set(state.on_pitch)) == 11, trial
            assert not set(state.on_pitch) & set(state.bench), trial
            assert not set(state.on_pitch) & set(state.came_off), trial
            assert state.substitutions_made <= window_rules.max_substitutions
            assert len(state.window_minutes) <= window_rules.max_windows
            assert (len(state.came_on), len(state.bench)) == (
                state.substitutions_made, 7 - state.substitutions_made)


def test_confirmation_windows_only_close() -> None:
    recorded = date(2026, 9, 5)
    for status in ("recorded", "verified", "disputed", "void"):
        seen = [confirmation_state(status, recorded,
                                   recorded + timedelta(days=offset))
                for offset in range(0, 31)]
        for earlier, later in itertools.pairwise(seen):
            assert later.days_since_recorded == (
                earlier.days_since_recorded + 1)
            assert later.confirm_by == earlier.confirm_by
            assert later.dispute_by == earlier.dispute_by
            if earlier.can_dispute is False:
                assert later.can_dispute is False, status
            if earlier.can_correct is False:
                assert later.can_correct is False, status


def test_sheet_shape_agrees_with_recount() -> None:
    rng = random.Random(20260912)
    limits = matchday_sheets.SheetLimits(
        min_starters=2, max_starters=11, max_bench=7)
    for trial in range(80):
        starter_count = rng.randint(0, 13)
        bench_count = rng.randint(0, 9)
        pool = list(range(1, 30))
        rng.shuffle(pool)
        starters = tuple(pool[:starter_count])
        bench = tuple(pool[starter_count:starter_count + bench_count])
        captain = rng.choice(pool[:5]) if pool else None
        verdict = matchday_sheets.validate_sheet_shape(
            starters, bench, captain, None, limits)
        codes = {blocker.split(":")[0] for blocker in verdict.blockers}
        assert ("starters_short" in codes) is (starter_count < 2), trial
        assert ("starters_over" in codes) is (starter_count > 11), trial
        assert ("bench_over" in codes) is (bench_count > 7), trial
        assert verdict.squad_size == starter_count + bench_count, trial
        assert ("captain_not_starting" in codes) is (
            captain is not None and captain not in starters), trial
        assert verdict.ok is (not verdict.blockers), trial
