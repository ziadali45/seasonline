"""Academy cohort progression between declared stages.

A cohort is judged stage by stage: how many entered, how
many progressed, and where the leak is largest.  Rates are
exact basis points per stage transition, never a blended
academy-wide figure that hides one broken stage.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("CohortStage", "ProgressionBoard", "ProgressionLine",
           "progression_board")


class CohortStage(NamedTuple):
    """Declared cohort counts at one academy stage."""

    cohort_stage: str
    cohort_entered: int
    cohort_progressed: int
    cohort_released: int


class ProgressionLine(NamedTuple):
    """Progression verdict for one stage transition."""

    progression_line_stage: str
    progression_line_entered: int
    progression_line_rate_bp: int
    progression_line_leaked: int
    progression_line_verdict: str


class ProgressionBoard(NamedTuple):
    """All stages with the largest leak named."""

    progression_lines: tuple[ProgressionLine, ...]
    progression_binding_stage: str
    progression_overall_bp: int


def progression_board(stages: Sequence[CohortStage], *,
                      min_rate_bp: int = 3000) -> ProgressionBoard:
    """Stage-by-stage progression rates for one cohort."""
    refuse_empty(stages, "progression_no_stages",
                 "no academy stages declared")
    lines: list[ProgressionLine] = []
    for stage in stages:
        refuse_negative("progression_count_negative",
                        f"stage {stage.cohort_stage!r}",
                        stage.cohort_entered, stage.cohort_progressed,
                        stage.cohort_released)
        rate_bp = basis_points_of(stage.cohort_progressed,
                                  stage.cohort_entered)
        leaked = stage.cohort_entered - stage.cohort_progressed
        verdict = ("no_entrants" if not stage.cohort_entered
                   else "below_floor" if rate_bp < min_rate_bp
                   else "progressing")
        lines.append(ProgressionLine(stage.cohort_stage,
                                     stage.cohort_entered, rate_bp,
                                     leaked, verdict))
    binding = max(lines, key=lambda line: line.progression_line_leaked)
    overall = basis_points_of(stages[-1].cohort_progressed,
                              stages[0].cohort_entered)
    return ProgressionBoard(tuple(lines),
                            binding.progression_line_stage, overall)
