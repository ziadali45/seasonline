"""Season sustainability report: declared metrics vs targets.

The season report gathers declared metrics (energy, waste,
travel, water) against their targets with direction: some
metrics must fall, diversion must rise.  Each metric is
judged on its own direction, and the report verdict counts
missed targets rather than averaging unlike units into a
single score that could hide a missed carbon target.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _report_bad
from seasonline.money import basis_points_of

__all__ = ("ReportBoard", "ReportLine", "ReportMetric", "report_board")

DIRECTIONS = ("lower_better", "higher_better")


class ReportMetric(NamedTuple):
    """One declared sustainability metric and target."""

    report_metric: str
    report_unit: str
    report_direction: str
    report_target: int
    report_actual: int


class ReportLine(NamedTuple):
    """Target verdict for one metric."""

    report_line_metric: str
    report_line_progress_bp: int
    report_line_gap: int
    report_line_verdict: str


class ReportBoard(NamedTuple):
    """Season report with missed targets named."""

    report_lines: tuple[ReportLine, ...]
    report_metrics: int
    report_met: int
    report_met_share_bp: int
    report_missed: tuple[str, ...]
    report_closest_miss: str | None
    report_missed_lower_better: int
    report_missed_higher_better: int
    report_verdict: str


def report_board(metrics: Sequence[ReportMetric]) -> ReportBoard:
    """Declared metrics judged against targets by direction."""
    refuse_empty(metrics, "report_no_metrics",
                 "no sustainability metrics declared")
    lines: list[ReportLine] = []
    missed: list[str] = []
    met = missed_lower = missed_higher = 0
    for metric in metrics:
        _report_bad(metric.report_direction not in DIRECTIONS,
                    "report_direction_unknown",
                    f"direction {metric.report_direction!r} undeclared")
        refuse_negative("report_count_negative",
                        f"metric {metric.report_metric!r}",
                        metric.report_target, metric.report_actual)
        if metric.report_direction == "lower_better":
            gap = metric.report_actual - metric.report_target
            progress_bp = basis_points_of(metric.report_target,
                                          metric.report_actual)
        else:
            gap = metric.report_target - metric.report_actual
            progress_bp = basis_points_of(metric.report_actual,
                                          metric.report_target)
        verdict = "target_met" if gap <= 0 else "target_missed"
        if verdict == "target_met":
            met += 1
        else:
            missed.append(metric.report_metric)
            if metric.report_direction == "lower_better":
                missed_lower += 1
            else:
                missed_higher += 1
        lines.append(ReportLine(metric.report_metric, progress_bp,
                                gap, verdict))
    lines.sort(key=lambda line: line.report_line_progress_bp)
    verdict = ("all_targets_met" if not missed
               else "targets_missed")
    closest_miss = None
    if missed:
        closest_miss = max(
            (line for line in lines
             if line.report_line_verdict == "target_missed"),
            key=lambda line: line.report_line_progress_bp,
        ).report_line_metric
    return ReportBoard(tuple(lines), len(lines), met,
                       basis_points_of(met, len(lines)),
                       tuple(sorted(missed)), closest_miss, missed_lower,
                       missed_higher, verdict)
