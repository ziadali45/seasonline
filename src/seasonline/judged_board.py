"""One judging core behind the declared-facts planning boards.

Finals, history, finance, safeguarding and broadcast boards all
judge declared rows the same way: an exact basis-point rate, a
signed difference, a verdict against a floor (or against plan),
the binding row named, and an overall rate.  Spelling that loop
per board let verdict and binding choices drift; boards now
declare their rows, verdicts and floor, and this core judges.
Typed row, line, board and summary records stay with each board.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("JudgedBoard", "JudgedLine", "judge_board", "summary_verdict")


class JudgedLine(NamedTuple):
    """One judged row: declared, achieved, rate, difference, verdict."""

    judged_name: str
    judged_declared: int
    judged_achieved: int
    judged_rate_bp: int
    judged_diff: int
    judged_verdict: str


class JudgedBoard(NamedTuple):
    """Judged lines with the binding row and overall rate named."""

    judged_lines: tuple[JudgedLine, ...]
    judged_binding: str
    judged_overall_bp: int
    judged_total_diff: int


def judge_board(rows: Sequence[tuple[str, int, int]], *, floor_bp: int,
                verdicts: tuple[str, str, str], prefix: str,
                binding_by_rate: bool = False, against_plan: bool = False,
                end_to_end: bool = False) -> JudgedBoard:
    """Judge declared rows against a floor, or against plan.

    Floor boards verdict empty, below-floor, then at-or-above;
    plan boards verdict early, late, then on-plan, with the
    difference signed achieved-minus-declared.  Binding is the
    largest difference unless the board binds on fullest rate.
    Overall is pooled, unless the board reads end to end.
    """
    refuse_empty(rows, f"{prefix}_no_rows", f"no {prefix} rows declared")
    refuse_range(floor_bp, 0, 10000, f"{prefix}_floor_range",
                 f"{prefix} floor", " basis points")
    judged: list[JudgedLine] = []
    for name, declared, achieved in rows:
        refuse_negative(f"{prefix}_count_negative",
                        f"{prefix} row {name!r}", declared, achieved)
        rate = basis_points_of(achieved, declared)
        diff = achieved - declared if against_plan else declared - achieved
        if against_plan:
            verdict = (verdicts[0] if diff < 0
                       else verdicts[1] if diff > 0 else verdicts[2])
        else:
            verdict = (verdicts[0] if not declared
                       else verdicts[1] if rate < floor_bp else verdicts[2])
        judged.append(JudgedLine(name, declared, achieved, rate, diff,
                                 verdict))
    binding = max(judged, key=lambda line: line.judged_rate_bp
                  if binding_by_rate else line.judged_diff)
    overall = (basis_points_of(rows[-1][2], rows[0][1]) if end_to_end
               else basis_points_of(sum(row[2] for row in rows),
                                    sum(row[1] for row in rows)))
    return JudgedBoard(tuple(judged), binding.judged_name, overall,
                       sum(line.judged_diff for line in judged))


def summary_verdict(prefix: str, overall_bp: int, floor_bp: int) -> str:
    """Headline verdict: overall rate against the declared floor."""
    return (f"{prefix}_summary_strong" if overall_bp >= floor_bp
            else f"{prefix}_summary_watch")
