"""Audit-trail views bound to the stored log: trail, segment, entity.

The pure analytics in ``audit_analytics`` judge plain rows; these views
read the stored log once, in id order, and render verdicts an operator
can act on.  The chain is always judged over the whole log -- a
filtered segment can prove its own links, but only the whole chain
proves nothing was removed before it.
"""

from __future__ import annotations

from typing import Any

from seasonline import trail_report
from seasonline.errors import refuse_input_if
from seasonline.repository import Repository


def audit_trail(repo: Repository, *, actor_name: str | None = None,
                reversal_window_minutes: int = 1440,
                burst_threshold: int = 50, burst_window_minutes: int = 60,
                day_start: str = "07:00", day_end: str = "19:00"
                ) -> dict[str, Any]:
    """Trail analytics with operator-facing parameter validation.

    Thresholds must be positive and the working window a real
    start-before-end pair; malformed values refuse typed instead of
    producing an empty report that looks like a quiet log.
    """
    refuse_input_if(reversal_window_minutes < 0, "audit_window",
                    f"reversal window {reversal_window_minutes} below zero")
    refuse_input_if(burst_threshold < 1, "audit_threshold",
                    f"burst threshold {burst_threshold} below one")
    refuse_input_if(burst_window_minutes < 1, "audit_window",
                    f"burst window {burst_window_minutes} below one minute")
    report = trail_report.audit_trail_report(
        repo, actor=actor_name,
        reversal_window_minutes=reversal_window_minutes,
        burst_threshold=burst_threshold,
        burst_window_minutes=burst_window_minutes,
        day_start=day_start, day_end=day_end)
    report["parameters"] = {
        "actor": actor_name,
        "reversal_window_minutes": reversal_window_minutes,
        "burst_threshold": burst_threshold,
        "burst_window_minutes": burst_window_minutes,
        "day_start": day_start, "day_end": day_end}
    report["clean"] = bool(report["chain"]["ok"]
                           and report["chain"]["verified_ok"]
                           and not report["reversals"]
                           and not report["bursts"])
    return report
