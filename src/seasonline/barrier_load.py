"""Crowd barrier load against declared rated strength.

Barrier load scales with crowd depth behind it: declared
persons per metre of barrier frontage against a rated limit,
per barrier run, with the exact excess stated.  A run with
no rated strength refuses rather than reading as safe.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _barrier_bad

__all__ = ("BarrierBoard", "BarrierLine", "BarrierRun", "barrier_board")


class BarrierRun(NamedTuple):
    """One barrier run: frontage, crowd behind, rated limit."""

    barrier_name: str
    barrier_frontage_m: int
    barrier_crowd_behind: int
    barrier_rated_per_metre: int


class BarrierLine(NamedTuple):
    """Load verdict for one barrier run."""

    barrier_line_name: str
    barrier_line_load_bp: int
    barrier_line_excess_people: int
    barrier_line_verdict: str


class BarrierBoard(NamedTuple):
    """All runs with the count over rated load."""

    barrier_lines: tuple[BarrierLine, ...]
    barrier_over_rated: int


def barrier_board(runs: Sequence[BarrierRun]) -> BarrierBoard:
    """Persons-per-metre load against each run's rating."""
    refuse_empty(runs, "barrier_no_runs", "no barrier runs declared")
    lines: list[BarrierLine] = []
    over = 0
    for run in runs:
        refuse_negative("barrier_count_negative",
                        f"barrier {run.barrier_name!r}",
                        run.barrier_crowd_behind)
        _barrier_bad(run.barrier_frontage_m <= 0
                     or run.barrier_rated_per_metre <= 0,
                     "barrier_rating_not_positive",
                     f"barrier {run.barrier_name!r} needs positive frontage "
                     "and rated load")
        capacity = run.barrier_frontage_m * run.barrier_rated_per_metre
        excess = max(0, run.barrier_crowd_behind - capacity)
        load_bp = run.barrier_crowd_behind * 10000 // capacity
        verdict = ("over_rated" if excess
                   else "at_rated_limit" if load_bp >= 9000
                   else "within_rating")
        over += verdict == "over_rated"
        lines.append(BarrierLine(run.barrier_name, load_bp, excess, verdict))
    lines.sort(key=lambda line: -line.barrier_line_load_bp)
    return BarrierBoard(tuple(lines), over)
